"""SQLite data layer. Schema follows the ER diagram from Experiment 2.

SQLite keeps the project runnable with zero setup. To move to MySQL/PostgreSQL
(as in the SRS), only this file needs to change.
"""
import os
import secrets
import sqlite3

from flask import current_app, g
from werkzeug.security import generate_password_hash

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


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    """Create tables and seed demo accounts if the DB is empty."""
    app.teardown_appcontext(close_db)
    with app.app_context():
        dev_mode = is_dev_mode(app)
        app.config["DEFAULT_STUDENT_PASSWORD"] = _resolve_password(
            "DEFAULT_STUDENT_PASSWORD", DEMO_DEFAULT_STUDENT_PASSWORD, dev_mode, "default student", app.logger
        )
        db = get_db()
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
