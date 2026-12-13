"""Database layer supporting Supabase (Postgres via DATABASE_URL) with SQLite fallback."""
from datetime import datetime, timezone
import atexit
import os
import re
import secrets
import sqlite3
import sys
import threading

from flask import current_app, g
from werkzeug.security import generate_password_hash

_INSERT_PK = {
    "users": "user_id",
    "academic_records": "record_id",
    "upload_batches": "batch_id",
    "predictions": "prediction_id",
}
_INSERT_RE = re.compile(r"^\s*INSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)\b", re.IGNORECASE)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name          TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin','teacher','student')),
    student_id    TEXT
);
CREATE TABLE IF NOT EXISTS students (
    student_id    TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    class_section TEXT NOT NULL DEFAULT '',
    enrolled_by   INTEGER REFERENCES users(user_id)
);
CREATE TABLE IF NOT EXISTS academic_records (
    record_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id       TEXT NOT NULL REFERENCES students(student_id),
    attendance       REAL NOT NULL,
    assignment_score REAL NOT NULL,
    previous_grade   REAL NOT NULL,
    study_hours      REAL NOT NULL,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS upload_batches (
    batch_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    filename       TEXT NOT NULL,
    uploaded_by    INTEGER REFERENCES users(user_id),
    saved_count    INTEGER NOT NULL DEFAULT 0,
    rejected_count INTEGER NOT NULL DEFAULT 0,
    sections       TEXT NOT NULL DEFAULT '',
    uploaded_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS predictions (
    prediction_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id       INTEGER NOT NULL REFERENCES academic_records(record_id),
    predicted_class TEXT NOT NULL,
    confidence      REAL NOT NULL,
    recommendation  TEXT NOT NULL,
    generated_by    INTEGER REFERENCES users(user_id),
    batch_id        INTEGER REFERENCES upload_batches(batch_id),
    generated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_records_student ON academic_records(student_id);
"""

DEMO_DEFAULT_STUDENT_PASSWORD = "student123"


def is_dev_mode(app=None):
    """Return True when running in debug, testing, or development mode."""
    if app is not None and (app.debug or app.config.get("TESTING")):
        return True
    if os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes"):
        return True
    env = (os.environ.get("FLASK_ENV") or os.environ.get("APP_ENV") or "").lower()
    return env in ("development", "dev", "local")


def _resolve_password(env_var, demo_default, dev_mode, label, logger=None):
    """Read password from env, fall back to demo default in dev, or generate once in prod."""
    val = os.environ.get(env_var)
    if val:
        return val
    if dev_mode:
        return demo_default
    generated = secrets.token_urlsafe(16)
    msg = f"[SECURITY] {env_var} not set in production; generated {label} password: {generated}"
    if logger is not None:
        logger.warning(msg)
    else:
        print(msg, flush=True)
    return generated


def _use_postgres(app=None):
    """Use Postgres when DATABASE_URL is set and not running isolated tests."""
    if "pytest" in sys.modules:
        return False
    if app is not None and app.config.get("TESTING"):
        return False
    return bool(os.environ.get("DATABASE_URL"))


def _normalize_val(v):
    if isinstance(v, datetime):
        if v.tzinfo is not None:
            v = v.astimezone(timezone.utc)
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return v


def _translate_sql(sql, with_returning=True):
    """Convert SQLite ? placeholders to Postgres %s and add RETURNING for identity PKs."""
    out = []
    in_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < len(sql) and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    translated = "".join(out)
    if with_returning and "RETURNING" not in translated.upper():
        m = _INSERT_RE.match(translated)
        if m and m.group(1).lower() in _INSERT_PK:
            translated = translated.rstrip().rstrip(";") + f" RETURNING {_INSERT_PK[m.group(1).lower()]}"
    return translated


class _PgRow:
    """Row wrapper supporting both key (row['col']) and index (row[0]) access."""

    __slots__ = ("_data", "_values")

    def __init__(self, columns, values):
        norm = tuple(_normalize_val(v) for v in values)
        self._values = norm
        self._data = dict(zip(columns, norm))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._data[key]

    def get(self, key, default=None):
        return self._data.get(key, default)

    def keys(self):
        return self._data.keys()

    def __contains__(self, key):
        return key in self._data


class _PgCursor:
    def __init__(self, cur, returning_pk=False):
        self._cur = cur
        self._cols = [d.name for d in cur.description] if cur.description else []
        self.lastrowid = None
        if returning_pk and cur.description:
            row = cur.fetchone()
            self.lastrowid = row[0] if row else None

    def fetchone(self):
        row = self._cur.fetchone()
        return _PgRow(self._cols, row) if row is not None else None

    def fetchall(self):
        return [_PgRow(self._cols, r) for r in self._cur.fetchall()]

    def __iter__(self):
        for r in self._cur:
            yield _PgRow(self._cols, r)


class _PgConnection:
    def __init__(self, conn, pool=None):
        self._conn = conn
        self._pool = pool

    def execute(self, sql, params=()):
        translated = _translate_sql(sql, with_returning=True)
        returning_pk = translated != _translate_sql(sql, with_returning=False)
        cur = self._conn.cursor()
        cur.execute(translated, tuple(params))
        return _PgCursor(cur, returning_pk=returning_pk)

    def executemany(self, sql, seq_of_params):
        translated = _translate_sql(sql, with_returning=False)
        cur = self._conn.cursor()
        cur.executemany(translated, [tuple(p) for p in seq_of_params])
        return cur

    def commit(self):
        self._conn.commit()

    def close(self):
        if self._conn is None:
            return
        conn, self._conn = self._conn, None
        if self._pool is not None:
            self._pool.putconn(conn)
        else:
            conn.close()


_pg_pool = None
_pg_pool_lock = threading.Lock()


def _get_pg_pool():
    global _pg_pool
    if _pg_pool is None:
        with _pg_pool_lock:
            if _pg_pool is None:
                from psycopg_pool import ConnectionPool

                _pg_pool = ConnectionPool(
                    conninfo=os.environ["DATABASE_URL"],
                    min_size=1,
                    max_size=5,
                    check=ConnectionPool.check_connection,
                    max_idle=300,
                    max_lifetime=1800,
                    timeout=10.0,
                    open=True,
                )
    return _pg_pool


def close_pg_pool():
    global _pg_pool
    with _pg_pool_lock:
        if _pg_pool is not None:
            _pg_pool.close()
            _pg_pool = None


atexit.register(close_pg_pool)


def get_db():
    if "db" not in g:
        if current_app.config.get("USE_POSTGRES"):
            pool = _get_pg_pool()
            g.db = _PgConnection(pool.getconn(), pool=pool)
        else:
            g.db = sqlite3.connect(current_app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    """Create tables (SQLite) and seed demo/initial accounts if the users table is empty."""
    use_pg = _use_postgres(app)
    app.config["USE_POSTGRES"] = use_pg
    app.teardown_appcontext(close_db)
    with app.app_context():
        dev_mode = is_dev_mode(app)
        app.config["DEFAULT_STUDENT_PASSWORD"] = _resolve_password(
            "DEFAULT_STUDENT_PASSWORD", DEMO_DEFAULT_STUDENT_PASSWORD, dev_mode, "default student", app.logger
        )
        db = get_db()
        if not use_pg:
            db.executescript(SCHEMA)
            try:
                db.execute("ALTER TABLE predictions ADD COLUMN batch_id INTEGER REFERENCES upload_batches(batch_id)")
            except sqlite3.OperationalError:
                pass
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            admin_pw = _resolve_password("ADMIN_PASSWORD", "admin123", dev_mode, "admin", app.logger)
            teacher_pw = _resolve_password("TEACHER_PASSWORD", "teacher123", dev_mode, "teacher", app.logger)
            db.executemany(
                "INSERT INTO users (username, password_hash, name, role) VALUES (?,?,?,?)",
                [
                    ("admin", generate_password_hash(admin_pw), "Administrator", "admin"),
                    ("teacher", generate_password_hash(teacher_pw), "Jaya Jain", "teacher"),
                ],
            )
            db.commit()


def ensure_student_account(db, student_id, name):
    """Give every student a login (username = student id, lowercase)."""
    username = student_id.lower()
    if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        return
    student_pw = current_app.config.get("DEFAULT_STUDENT_PASSWORD")
    if not student_pw:
        student_pw = _resolve_password(
            "DEFAULT_STUDENT_PASSWORD",
            DEMO_DEFAULT_STUDENT_PASSWORD,
            is_dev_mode(current_app),
            "default student",
            current_app.logger,
        )
        current_app.config["DEFAULT_STUDENT_PASSWORD"] = student_pw
    db.execute(
        "INSERT INTO users (username, password_hash, name, role, student_id) VALUES (?,?,?,?,?)",
        (username, generate_password_hash(student_pw), name, "student", student_id),
    )


def save_prediction(db, user_id, student_id, name, class_section, clean, result, batch_id=None):
    """Upsert the student, store the academic record and the prediction. Returns prediction_id."""
    existing = db.execute("SELECT 1 FROM students WHERE student_id=?", (student_id,)).fetchone()
    if existing:
        db.execute("UPDATE students SET name=?, class_section=? WHERE student_id=?",
                   (name, class_section, student_id))
    else:
        db.execute("INSERT INTO students (student_id, name, class_section, enrolled_by) VALUES (?,?,?,?)",
                   (student_id, name, class_section, user_id))
    ensure_student_account(db, student_id, name)

    cur = db.execute(
        "INSERT INTO academic_records (student_id, attendance, assignment_score, previous_grade, study_hours)"
        " VALUES (?,?,?,?,?)",
        (student_id, clean["attendance"], clean["assignment_score"],
         clean["previous_grade"], clean["study_hours"]),
    )
    cur = db.execute(
        "INSERT INTO predictions (record_id, predicted_class, confidence, recommendation, generated_by, batch_id)"
        " VALUES (?,?,?,?,?,?)",
        (cur.lastrowid, result["predicted_class"], result["confidence"],
         result["recommendation"], user_id, batch_id),
    )
    return cur.lastrowid


PREDICTION_JOIN = """
SELECT p.prediction_id, p.predicted_class, p.confidence, p.recommendation, p.generated_at,
       r.attendance, r.assignment_score, r.previous_grade, r.study_hours,
       s.student_id, s.name, s.class_section
FROM predictions p
JOIN academic_records r ON r.record_id = p.record_id
JOIN students s ON s.student_id = r.student_id
"""
