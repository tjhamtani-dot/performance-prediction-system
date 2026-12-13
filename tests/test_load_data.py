"""Tests for scripts/load_data_to_supabase.py student account creation."""
import os
import sys

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db as database  # noqa: E402
from app import create_app  # noqa: E402
from scripts import load_data_to_supabase as loader  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})


def test_ensure_student_accounts_creates_missing_and_is_idempotent(app):
    secret_pw = "TestStudentPass!99"
    with app.app_context():
        db = database.get_db()
        db.execute(
            "INSERT INTO students (student_id, name, class_section) VALUES (?,?,?)",
            ("STU1001", "Alice Kumar", "10-A"),
        )
        db.execute(
            "INSERT INTO students (student_id, name, class_section) VALUES (?,?,?)",
            ("STU1002", "Bob Verma", "10-B"),
        )
        # Pre-existing account for STU1002 with a different password that must not be overwritten.
        custom_hash = generate_password_hash("existing-custom-pw")
        db.execute(
            "INSERT INTO users (username, password_hash, name, role, student_id) VALUES (?,?,?,?,?)",
            ("stu1002", custom_hash, "Bob Verma", "student", "STU1002"),
        )
        db.commit()

        created, skipped = loader.ensure_student_accounts(db, secret_pw)
        assert (created, skipped) == (1, 1)

        stu1 = db.execute("SELECT * FROM users WHERE username=?", ("stu1001",)).fetchone()
        assert stu1 is not None
        assert stu1["role"] == "student"
        assert stu1["name"] == "Alice Kumar"
        assert stu1["student_id"] == "STU1001"
        assert check_password_hash(stu1["password_hash"], secret_pw)

        stu2 = db.execute("SELECT * FROM users WHERE username=?", ("stu1002",)).fetchone()
        assert stu2["password_hash"] == custom_hash

        # Second run must be a no-op.
        created2, skipped2 = loader.ensure_student_accounts(db, secret_pw)
        assert (created2, skipped2) == (0, 2)


def test_load_csvs_requires_default_student_password(monkeypatch, capsys):
    monkeypatch.setattr(loader, "load_dotenv", lambda: None)
    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/db")
    monkeypatch.delenv("DEFAULT_STUDENT_PASSWORD", raising=False)

    with pytest.raises(SystemExit) as exc:
        loader.load_csvs()

    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "DEFAULT_STUDENT_PASSWORD" in captured.err
    assert "generated" not in captured.out.lower()
    assert "generated" not in captured.err.lower()


def test_load_csvs_backfills_existing_students_without_logging_password(
    tmp_path, monkeypatch, capsys, caplog
):
    secret_pw = "NeverPrintThisSecret#42"
    db_path = str(tmp_path / "loader.db")

    orig_init_db = database.init_db

    def init_sqlite_db(app_obj):
        app_obj.config["DATABASE"] = db_path
        app_obj.config["TESTING"] = True
        return orig_init_db(app_obj)

    monkeypatch.setattr(loader, "load_dotenv", lambda: None)
    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/db")
    monkeypatch.setenv("DEFAULT_STUDENT_PASSWORD", secret_pw)
    monkeypatch.setattr(database, "init_db", init_sqlite_db)

    # First run loads all CSVs and creates student accounts.
    loader.load_csvs()

    # Simulate legacy state: delete student users while keeping students and upload_batches,
    # then run load_csvs() again to verify it backfills accounts for existing students.
    app = create_app({"TESTING": True, "DATABASE": db_path})
    with app.app_context():
        db = database.get_db()
        db.execute("DELETE FROM users WHERE role='student'")
        db.commit()
        student_count = db.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        assert student_count == 40

    loader.load_csvs()

    with app.app_context():
        db = database.get_db()
        users = db.execute(
            "SELECT username, password_hash, name, role, student_id FROM users WHERE role='student'"
        ).fetchall()
        assert len(users) == 40
        assert all(check_password_hash(u["password_hash"], secret_pw) for u in users)

    captured = capsys.readouterr()
    assert secret_pw not in captured.out
    assert secret_pw not in captured.err
    assert secret_pw not in caplog.text
