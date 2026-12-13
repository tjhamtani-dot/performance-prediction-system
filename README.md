# AI-Based Student Performance Prediction System

A web application that predicts whether a student is **High**, **Average** or **At-Risk** from
attendance, assignment score, previous grade and daily study hours, then gives a recommendation.
Built from the SRS, DFD, Structure Chart, UML and Java design produced in Experiments 1-7, and
deployed as a production-style service (Render + Supabase PostgreSQL).

Team: Tanisha Jhamtani (25EJCCA340), Tushti Sharma (25EJCCA350) - Faculty: Jaya Jain
Department of CSE (AI), Jaipur Engineering College and Research Centre

## Tech stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.11, Flask, Gunicorn |
| Machine learning | scikit-learn (Random Forest), pandas, numpy, joblib |
| Database | Supabase PostgreSQL (production), SQLite (local development and tests) |
| DB access | psycopg 3 with a connection pool (`psycopg-pool`) |
| Hosting | Render (web service), UptimeRobot (keep-alive monitor) |
| Frontend | Jinja templates, plain CSS and JavaScript, gzip via Flask-Compress |

## Quick start (local)

```bash
git clone https://github.com/tjhamtani-dot/performance-prediction-system.git
cd performance-prediction-system

python -m venv venv
venv\Scripts\activate          # Windows PowerShell: venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env         # then edit .env (see Configuration)
python app.py                  # http://127.0.0.1:5000
```

Without `DATABASE_URL` the app uses a local SQLite file in `instance/`, which is the easiest way
to run it on your own machine. The model trains itself on first run (a few seconds). To retrain
manually: `python ml/train_model.py`.

### Demo mode

Demo credentials and demo data appear **only in development mode** (`FLASK_DEBUG=1`):

```powershell
$env:FLASK_DEBUG="1"
python app.py
```

In production, demo credentials are hidden from the login page and demo seeding is disabled.

## Configuration

All secrets come from environment variables (loaded from `.env` locally by `python-dotenv`).
Real environment variables always win over the `.env` file. **Never commit `.env`.**

| Variable | Required | Purpose |
|----------|----------|---------|
| `DATABASE_URL` | Production | Supabase PostgreSQL connection string (use the session pooler). URL-encode special characters in the password, or use letters and numbers only. |
| `SECRET_KEY` | Production | Signs session cookies. Use 30+ random characters. |
| `ADMIN_PASSWORD` | Production | Password for the seeded `admin` account |
| `TEACHER_PASSWORD` | Production | Password for the seeded `teacher` account |
| `DEFAULT_STUDENT_PASSWORD` | Production | Initial password for student accounts |
| `FLASK_DEBUG` | Never in production | Enables dev mode, demo credentials and demo seeding |

If an account password variable is unset in production, the app generates a random password and
logs it once. Set the variables so you know the logins. `.env.example` lists every variable with
placeholder values.

## Accounts

| Role | Username | Password |
|------|----------|----------|
| Admin | `admin` | value of `ADMIN_PASSWORD` |
| Teacher | `teacher` | value of `TEACHER_PASSWORD` |
| Student | student ID in lower case (e.g. `stu1001`) | value of `DEFAULT_STUDENT_PASSWORD` |

Passwords are stored as salted scrypt hashes. Students see only their own results.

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
admin user management, a JSON endpoint `POST /api/predict`, and a `GET /healthz` health check.

## Project layout

```
app.py                         Flask routes, auth, CSRF, CSV handling, /healthz
db.py                          Database layer (PostgreSQL pool, SQLite fallback), schema, seeding
ml/train_model.py              Dataset generation + Random Forest training
ml/predictor.py                Validation, prediction (model cached per process), recommendations
scripts/load_data_to_supabase.py   One-time, re-runnable loader: CSVs + student accounts
supabase/schema.sql            PostgreSQL tables, indexes and Row Level Security
templates/, static/            UI
data/                          sample_students.csv, class_11/12_students.csv, training_data.csv
tests/                         test_app.py, test_load_data.py, conftest.py
Procfile                       Gunicorn start command
.env.example                   Environment variable template (placeholders only)
```

## Database setup (Supabase)

1. Create a Supabase project and note the database password (letters and numbers only is easiest).
2. Open **SQL Editor**, paste the contents of `supabase/schema.sql` and run it. This creates the
   five tables (`users`, `students`, `academic_records`, `upload_batches`, `predictions`), indexes,
   and enables Row Level Security with no public policies, so only the Flask backend can reach the data.
3. Put `DATABASE_URL` and the password variables in `.env`.
4. Load the data and accounts:

```bash
python scripts/load_data_to_supabase.py
```

The loader reads the CSVs in `data/`, skips batches that are already loaded, and creates a login
for every student that has none. It is safe to run more than once and never prints passwords.

## Deployment (Render)

| Setting | Value |
|---------|-------|
| Runtime | Python 3 |
| Build command | `pip install -r requirements.txt && python ml/train_model.py` |
| Start command | `gunicorn app:app --workers 1 --threads 4 --timeout 60` |
| Environment | `DATABASE_URL`, `SECRET_KEY`, `ADMIN_PASSWORD`, `TEACHER_PASSWORD`, `DEFAULT_STUDENT_PASSWORD` |

Notes:

- `ml/model.joblib` is not stored in Git. The build step trains it, and the app also trains it
  automatically if the file is missing. `scikit-learn` is pinned (`==1.9.1`) so the model that is
  trained is the model that is loaded.
- Choose the Render region closest to the Supabase region to reduce query latency.
- The free Render tier sleeps after about 15 minutes without traffic. An UptimeRobot HTTP monitor
  on `/healthz` (every 5 minutes) keeps it awake. Because `/healthz` runs `SELECT 1`, it also keeps
  the free Supabase project from pausing after a week of inactivity.
- Do not set `FLASK_DEBUG` in production.

## Security

- Secrets are read only from environment variables. `.env` and `venv/` are in `.gitignore`.
- CSRF protection on all state-changing requests.
- Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` outside development.
- Role checks on every protected route; students can only open their own results.
- CSV exports neutralise spreadsheet formula injection.
- Row Level Security is enabled on every table.
- `/healthz` returns only `{"status": "ok"}` or `{"status": "error"}`, never configuration or errors.
- If a key or password is ever exposed, rotate it (Supabase: Project Settings, then Database or API Keys).

## Performance

- PostgreSQL connection pool instead of a new connection per request, with stale-connection checks.
- Model loaded once per process; single-row predictions use a lightweight numpy array.
- Dashboard "latest prediction" query uses a single window-function pass; extra indexes on
  prediction class, generation time and class section.
- gzip compression for HTML, CSS, JS and JSON; long-lived cache headers on `/static` files.
- Login uses scrypt, which is deliberately slow. It is the slowest step on small CPUs and is kept
  for security.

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

GET /healthz             (public)
-> {"status": "ok"}      200 when the database responds, 503 otherwise
```

## Tests

```bash
python -m pytest -q
```

28 tests cover prediction cases (TC-01 to TC-08 from Experiment 6), validation, login, CSRF, role
access, CSV upload, export, the JSON API, `/healthz`, and the Supabase loader. Tests run against an
isolated SQLite database and never read `.env` or touch `DATABASE_URL`.

## Important limitations (please read)

- **The model is trained on synthetic data.** No real student records are included. Labels are
  generated from a weighted score (attendance 30%, assignments 25%, previous grade 30%, study
  hours 15%) plus noise, so the reported ~83% test accuracy measures how well the model recovers
  that rule, **not** how well it predicts real students. To use it for real, replace
  `data/training_data.csv` with real historical records (same columns plus a `performance` label)
  and retrain.
- Class imbalance is handled with balanced class weights; At-Risk recall on the synthetic test set
  is about 80%. Treat predictions as an early-warning aid for a teacher, not a decision.
- There is no login rate limiting yet. Add it before real-world use.
- On the free hosting tiers, the first request after a deploy or a long idle period can be slow.
- Tree models need no feature scaling, so "preprocessing" here is validation plus building a typed
  feature vector.
