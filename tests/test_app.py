"""Tests. TC-xx ids match the test cases written in Experiment 6."""
import io
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from ml import predictor  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf_from(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="_csrf" value="([0-9a-f]+)"', html).group(1)


def login(client, username, password):
    tok = csrf_from(client)
    return client.post("/login", data={"username": username, "password": password, "_csrf": tok})


def teacher(client):
    login(client, "teacher", "teacher123")
    return client


def token(client):
    """CSRF token for the logged-in session (taken from any rendered page)."""
    html = client.get("/predict").get_data(as_text=True)
    return re.search(r'name="_csrf" value="([0-9a-f]+)"', html).group(1)


def form(**over):
    base = {"student_id": "STU9001", "name": "Test Student", "class_section": "10-A",
            "attendance": "95", "assignment_score": "90", "previous_grade": "88", "study_hours": "5"}
    base.update(over)
    return base


# ------------------------------------------------------------ model / TC cases
def test_tc01_high_performer():
    clean, errs = predictor.validate_record(
        {"attendance": 95, "assignment_score": 90, "previous_grade": 88, "study_hours": 5})
    assert not errs
    assert predictor.predict(clean)["predicted_class"] == "High"


def test_tc02_average_performer():
    clean, _ = predictor.validate_record(
        {"attendance": 70, "assignment_score": 65, "previous_grade": 60, "study_hours": 2})
    assert predictor.predict(clean)["predicted_class"] == "Average"


def test_tc03_at_risk():
    clean, _ = predictor.validate_record(
        {"attendance": 40, "assignment_score": 35, "previous_grade": 30, "study_hours": 0.5})
    r = predictor.predict(clean)
    assert r["predicted_class"] == "At-Risk"
    assert "mentoring" in r["recommendation"].lower()  # TC-07


def test_tc04_attendance_out_of_range():
    _, errs = predictor.validate_record(
        {"attendance": 120, "assignment_score": 70, "previous_grade": 65, "study_hours": 3})
    assert errs and "attendance" in errs[0]


def test_tc08_negative_study_hours():
    _, errs = predictor.validate_record(
        {"attendance": 80, "assignment_score": 70, "previous_grade": 65, "study_hours": -2})
    assert errs and "study hours" in errs[0]


def test_non_numeric_and_missing_rejected():
    _, errs = predictor.validate_record({"attendance": "abc", "assignment_score": 70, "previous_grade": 65})
    assert len(errs) == 2


def test_confidence_is_probability():
    clean, _ = predictor.validate_record(
        {"attendance": 75, "assignment_score": 70, "previous_grade": 70, "study_hours": 3})
    r = predictor.predict(clean)
    assert 0 < r["confidence"] <= 1
    assert abs(sum(r["probabilities"].values()) - 1) < 0.01


# ---------------------------------------------------------------- auth / access
def test_login_required(client):
    assert client.get("/dashboard").status_code == 302
    assert client.get("/predict").status_code == 302


def test_bad_login(client):
    r = login(client, "teacher", "wrong")
    assert b"Invalid username or password" in r.data


def test_csrf_enforced(client):
    teacher(client)
    r = client.post("/predict", data=form())  # no token
    assert r.status_code == 400


def test_predict_flow_saves_and_shows_result(client):
    teacher(client)
    r = client.post("/predict", data={**form(), "_csrf": token(client)}, follow_redirects=True)
    assert r.status_code == 200
    assert b"High" in r.data and b"Test Student" in r.data
    assert b"/report/" in r.data


def test_invalid_form_rejected_not_saved(client):
    teacher(client)
    r = client.post("/predict", data={**form(attendance="150"), "_csrf": token(client)})
    assert r.status_code == 400
    assert b"Attendance must be between 0 and 100" in r.data
    assert b"Test Student" not in client.get("/history").data


def test_bad_student_id_rejected(client):
    teacher(client)
    r = client.post("/predict", data={**form(student_id="../etc"), "_csrf": token(client)})
    assert r.status_code == 400


def test_student_sees_only_own_results(client, app):
    teacher(client)
    t = token(client)
    client.post("/predict", data={**form(student_id="STU1", name="One"), "_csrf": t})
    r2 = client.post("/predict", data={**form(student_id="STU2", name="Two"), "_csrf": t})
    other_pid = int(r2.headers["Location"].rstrip("/").split("/")[-1])
    client.post("/logout", data={"_csrf": t})

    s = app.test_client()
    assert login(s, "stu1", "student123").status_code == 302
    assert b"One" in s.get("/my-result").data
    assert s.get(f"/result/{other_pid}").status_code == 403
    assert s.get("/dashboard").status_code == 403
    assert s.get("/history").status_code == 403


def test_teacher_cannot_open_admin_page(client):
    teacher(client)
    assert client.get("/admin/users").status_code == 403


def test_admin_creates_teacher(client):
    login(client, "admin", "admin123")
    t = re.search(r'name="_csrf" value="([0-9a-f]+)"', client.get("/admin/users").get_data(as_text=True)).group(1)
    client.post("/admin/users", data={"_csrf": t, "name": "New T", "username": "newt",
                                      "password": "longenough1", "role": "teacher"})
    c2 = client.application.test_client()
    assert login(c2, "newt", "longenough1").status_code == 302


# ------------------------------------------------------------------------ CSV
def upload(client, text):
    return client.post("/upload", data={
        "_csrf": token(client),
        "file": (io.BytesIO(text.encode()), "s.csv")}, content_type="multipart/form-data")


HEADER = "student_id,name,class_section,attendance,assignment_score,previous_grade,study_hours\n"


def test_csv_batch_with_bad_row(client):
    teacher(client)
    r = upload(client, HEADER + "A1,Good One,10-A,95,90,88,5\nA2,Bad One,10-A,200,50,50,2\nA3,Low One,10-B,35,30,30,0.5\n")
    assert r.status_code == 200
    assert b"2 predicted" in r.data and b"1 rejected" in r.data
    assert b"Bad One" not in r.data.split(b"Predictions")[-1]


def test_csv_missing_column(client):
    teacher(client)
    r = upload(client, "student_id,name\nA1,x\n")
    assert r.status_code == 400 and b"Missing column" in r.data


def test_csv_row_limit(client):
    teacher(client)
    rows = "".join(f"S{i},N,10-A,80,80,80,3\n" for i in range(501))
    assert upload(client, HEADER + rows).status_code == 400


def test_sample_csv_loads(client):
    teacher(client)
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "sample_students.csv")) as f:
        r = upload(client, f.read())
    assert b"20 predicted" in r.data and b"0 rejected" in r.data


def test_export_neutralises_csv_formulas(client):
    teacher(client)
    client.post("/predict", data={**form(name="=HYPERLINK(1)"), "_csrf": token(client)})
    out = client.get("/export.csv").get_data(as_text=True)
    assert "'=HYPERLINK(1)" in out


def test_history_filter(client):
    teacher(client)
    upload(client, HEADER + "A1,Good One,10-A,95,90,88,5\nA3,Low One,10-B,35,30,30,0.5\n")
    r = client.get("/history?category=At-Risk")
    assert b"Low One" in r.data and b"Good One" not in r.data


# ------------------------------------------------------------------------ API
def test_api_predict(client):
    teacher(client)
    r = client.post("/api/predict", json={"attendance": 40, "assignment_score": 35,
                                          "previous_grade": 30, "study_hours": 0.5},
                    headers={"X-CSRF-Token": token(client)})
    assert r.status_code == 200 and r.get_json()["predicted_class"] == "At-Risk"


def test_api_requires_auth_and_validates(client):
    assert client.post("/api/predict", json={}).status_code in (400, 401)
    teacher(client)
    r = client.post("/api/predict", json={"attendance": -1}, headers={"X-CSRF-Token": token(client)})
    assert r.status_code == 400 and "errors" in r.get_json()


def test_healthz_public_and_handles_db_error(client, monkeypatch):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok"}

    def broken_db():
        raise RuntimeError("secret db connection string or stack detail")

    monkeypatch.setattr("db.get_db", broken_db)
    r_err = client.get("/healthz")
    assert r_err.status_code == 503
    assert r_err.get_json() == {"status": "error"}
    assert b"secret db connection" not in r_err.data
