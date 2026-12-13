# AI-Based Student Performance Prediction System

A web application that predicts whether a student is **High**, **Average** or **At-Risk** from
attendance, assignment score, previous grade and daily study hours, then gives a recommendation.
Built from the SRS, DFD, Structure Chart, UML and Java design produced in Experiments 1-7.

Team: Tanisha Jhamtani (25EJCCA340), Tushti Sharma (25EJCCA350) - Faculty: Jaya Jain
Department of CSE (AI), Jaipur Engineering College and Research Centre

## Quick start

```bash
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000
```

The model trains itself on first run (a few seconds). To retrain manually: `python ml/train_model.py`.

| Role    | Username            | Password     |
|---------|---------------------|--------------|
| Teacher | `teacher`           | `teacher123` |
| Admin   | `admin`             | `admin123`   |
| Student | student ID, lower-case (e.g. `stu1001`) | `student123` |

Student accounts are created automatically the first time a student is assessed. Upload
`data/sample_students.csv` (20 students) from the **Upload CSV** page to see the dashboard filled in.
Change the demo passwords before using this anywhere real.

## Features (mapped to SRS functional requirements)

| SRS | Feature | Where |
|-----|---------|-------|
| FR-01 | Login for admin / teacher / student, role-based access | `app.py` (`login_required`) |
| FR-02 | Enter one student or upload a CSV (up to 500 rows) | `/predict`, `/upload` |
| FR-03 | Validation of every field (type and range), per-row error report for CSV | `ml/predictor.py: validate_record` |
| FR-04 | ML prediction (Random Forest) | `ml/predictor.py: predict` |
| FR-05 | Category plus confidence score | result page, dashboard |
| FR-06 | Recommendation per category | `ml/predictor.py: RECOMMENDATIONS` |
| FR-07 | Prediction history stored in the database | `db.py`, `/history` |
| FR-08 | Downloadable report (text) and full export (CSV) | `/report/<id>.txt`, `/export.csv` |

Also included: teacher/admin dashboard (distribution, at-risk list), student self-service view,
admin user management, and a JSON endpoint `POST /api/predict`.

## Project layout

```
app.py              Flask routes, auth, CSRF, CSV handling
db.py               SQLite schema (follows the ER diagram) and queries
ml/train_model.py   Dataset generation + Random Forest training
ml/predictor.py     Validation, prediction, recommendations
templates/, static/ UI
data/               sample_students.csv, training_data.csv (generated)
tests/test_app.py   24 tests (includes TC-01 to TC-08 from Experiment 6)
```

## CSV format

Header row with these columns, in any order:
`student_id, name, class_section, attendance, assignment_score, previous_grade, study_hours`

Ranges: attendance / assignment / previous grade 0-100, study hours 0-24. Invalid rows are skipped
and listed with the reason; valid rows are still processed.

## API

```
POST /api/predict        (logged-in teacher/admin; send header X-CSRF-Token)
{"attendance": 80, "assignment_score": 70, "previous_grade": 65, "study_hours": 3}
-> {"predicted_class": "Average", "confidence": 0.87, "probabilities": {...}, "recommendation": "..."}
```

## Tests

```bash
python -m pytest -q
```

## Important limitations (please read)

- **The model is trained on synthetic data.** No real student records are included. Labels are
  generated from a weighted score (attendance 30%, assignments 25%, previous grade 30%, study
  hours 15%) plus noise, so the reported ~83% test accuracy measures how well the model recovers
  that rule, **not** how well it predicts real students. To use it for real, replace
  `data/training_data.csv` with real historical records (same columns plus a `performance` label)
  and retrain.
- Class imbalance is handled with balanced class weights; At-Risk recall on the synthetic test set
  is about 80%. Treat predictions as an early-warning aid for a teacher, not a decision.
- Database is SQLite for zero-setup. The SRS names MySQL/PostgreSQL; only `db.py` needs changing.
- Runs on Flask's built-in server over HTTP. For deployment use a production WSGI server behind
  HTTPS, set `SECRET_KEY`, and add login rate limiting.
- Tree models need no feature scaling, so "preprocessing" here is validation plus building a typed
  feature vector.
