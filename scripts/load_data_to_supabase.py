"""One-time, idempotent loader to populate Supabase (Postgres) from data/*.csv.

Usage:
    python scripts/load_data_to_supabase.py

Requires DATABASE_URL in environment / .env and supabase/schema.sql already applied.
"""
import csv
import os
import sys

from dotenv import load_dotenv
from flask import Flask
from werkzeug.security import generate_password_hash

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

import db as database  # noqa: E402
from ml import predictor  # noqa: E402

DEMO_FILES = [
    "sample_students.csv",
    "class_11_students.csv",
    "class_12_students.csv",
]


def ensure_student_accounts(db, student_pw):
    """Create a student login in users for every student without an account."""
    students = db.execute("SELECT student_id, name FROM students ORDER BY student_id").fetchall()
    created_cnt, skipped_cnt = 0, 0
    for student in students:
        sid = student["student_id"]
        username = sid.lower()
        existing = db.execute(
            "SELECT 1 FROM users WHERE username=? OR student_id=?",
            (username, sid),
        ).fetchone()
        if existing:
            skipped_cnt += 1
            continue
        db.execute(
            "INSERT INTO users (username, password_hash, name, role, student_id) VALUES (?,?,?,?,?)",
            (username, generate_password_hash(student_pw), student["name"], "student", sid),
        )
        created_cnt += 1
    if created_cnt:
        db.commit()
    return created_cnt, skipped_cnt


def load_csvs():
    load_dotenv()
    if not os.environ.get("DATABASE_URL"):
        print("Error: DATABASE_URL is not set in the environment or .env.", file=sys.stderr)
        sys.exit(1)
    default_student_pw = os.environ.get("DEFAULT_STUDENT_PASSWORD")
    if not default_student_pw:
        print("Error: DEFAULT_STUDENT_PASSWORD is not set in the environment or .env.", file=sys.stderr)
        sys.exit(1)

    app = Flask(__name__)
    database.init_db(app)

    with app.app_context():
        db = database.get_db()
        teacher = db.execute("SELECT user_id FROM users WHERE username=?", ("teacher",)).fetchone()
        uid = teacher["user_id"] if teacher else None

        for fname in DEMO_FILES:
            path = os.path.join(BASE, "data", fname)
            if not os.path.exists(path):
                print(f"Skipping missing file: {fname}")
                continue

            existing_batch = db.execute(
                "SELECT batch_id FROM upload_batches WHERE filename=?", (fname,)
            ).fetchone()
            if existing_batch:
                print(f"Skipping {fname}: batch already loaded (batch_id={existing_batch['batch_id']}).")
                continue

            with open(path, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))

            cur = db.execute(
                "INSERT INTO upload_batches (filename, uploaded_by) VALUES (?,?)",
                (fname, uid),
            )
            batch_id = cur.lastrowid
            saved_cnt, skipped_cnt, sections_seen = 0, 0, set()

            for row in rows:
                sid = (row.get("student_id") or "").strip()
                name = (row.get("name") or "").strip()
                section = (row.get("class_section") or "").strip()
                clean, errors = predictor.validate_record(row)
                if not sid or not name or errors:
                    continue
                if db.execute("SELECT 1 FROM students WHERE student_id=?", (sid,)).fetchone():
                    skipped_cnt += 1
                    continue
                if section:
                    sections_seen.add(section)
                result = predictor.predict(clean)
                database.save_prediction(db, uid, sid, name, section, clean, result, batch_id=batch_id)
                saved_cnt += 1

            db.execute(
                "UPDATE upload_batches SET saved_count=?, sections=? WHERE batch_id=?",
                (saved_cnt, ", ".join(sorted(sections_seen)), batch_id),
            )
            db.commit()
            print(f"Loaded {fname}: {saved_cnt} saved, {skipped_cnt} already existed.")

        created_cnt, acct_skipped_cnt = ensure_student_accounts(db, default_student_pw)
        print(f"Student accounts: {created_cnt} created, {acct_skipped_cnt} already existed.")


if __name__ == "__main__":
    load_csvs()
