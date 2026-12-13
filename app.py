"""AI-Based Student Performance Prediction System - Flask application."""
import csv
import io
import os
import re
import secrets
from functools import wraps

from dotenv import load_dotenv
from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from flask_compress import Compress
from werkzeug.security import check_password_hash, generate_password_hash

import db as database
from ml import predictor

load_dotenv()

BASE = os.path.dirname(os.path.abspath(__file__))
MAX_BATCH_ROWS = 500
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
CSV_COLUMNS = ["student_id", "name", "class_section", "attendance",
               "assignment_score", "previous_grade", "study_hours"]


def _secret_key():
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    os.makedirs(os.path.join(BASE, "instance"), exist_ok=True)
    path = os.path.join(BASE, "instance", "secret.key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(path, 0o600)
    with open(path) as f:
        return f.read().strip()


def create_app(test_config=None):
    app = Flask(__name__)
    os.makedirs(os.path.join(BASE, "instance"), exist_ok=True)
    app.config.update(
        SECRET_KEY=_secret_key(),
        DATABASE=os.path.join(BASE, "instance", "students.db"),
        MAX_CONTENT_LENGTH=1024 * 1024,  # 1 MB upload cap
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SEND_FILE_MAX_AGE_DEFAULT=31536000,
        COMPRESS_MIMETYPES=[
            "text/html",
            "text/css",
            "text/javascript",
            "application/javascript",
            "application/json",
        ],
        COMPRESS_ALGORITHM=["gzip"],
        COMPRESS_MIN_SIZE=500,
    )
    if test_config:
        app.config.update(test_config)
    app.config["SESSION_COOKIE_SECURE"] = not (app.config.get("TESTING") or database.is_dev_mode(app))
    Compress(app)
    database.init_db(app)

    if not app.config.get("TESTING") and database.is_dev_mode(app):
        _seed_demo_data(app)

    # ------------------------------------------------------------------ helpers
    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        return session["_csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def load_user_and_check_csrf():
        if request.endpoint == "static" and request.method == "GET":
            g.user = None
            return
        uid = session.get("user_id")
        g.user = None
        if uid is not None:
            g.user = database.get_db().execute(
                "SELECT user_id, username, name, role, student_id FROM users WHERE user_id=?",
                (uid,),
            ).fetchone()
        if request.method == "POST":
            sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
            if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
                abort(400, "Invalid or missing CSRF token.")

    @app.after_request
    def add_static_cache_headers(response):
        if request.endpoint == "static" and response.status_code == 200 and not app.debug:
            response.headers["Cache-Control"] = "public, max-age=31536000"
        return response

    def login_required(*roles):
        def deco(fn):
            @wraps(fn)
            def wrapper(*a, **kw):
                if g.user is None:
                    if request.path.startswith("/api/"):
                        return jsonify(error="authentication required"), 401
                    return redirect(url_for("login"))
                if roles and g.user["role"] not in roles:
                    abort(403)
                return fn(*a, **kw)
            return wrapper
        return deco

    staff = ("admin", "teacher")

    def parse_form_record(src):
        """Validate student id/name/class and the four numeric features."""
        errors = []
        sid = (src.get("student_id") or "").strip()
        name = (src.get("name") or "").strip()
        section = (src.get("class_section") or "").strip()
        if not ID_RE.match(sid):
            errors.append("student id must be 1-20 letters, digits, '-' or '_'")
        if not (1 <= len(name) <= 80):
            errors.append("name is required (max 80 characters)")
        if len(section) > 20:
            errors.append("class/section must be at most 20 characters")
        clean, feat_errors = predictor.validate_record(src)
        return sid, name, section, clean, errors + feat_errors

    def latest_predictions_sql(where="", order="generated_at DESC, prediction_id DESC"):
        return (
            "SELECT prediction_id, predicted_class, confidence, recommendation, generated_at,"
            "       attendance, assignment_score, previous_grade, study_hours,"
            "       student_id, name, class_section"
            " FROM ("
            "   SELECT p.prediction_id, p.predicted_class, p.confidence, p.recommendation, p.generated_at,"
            "          r.attendance, r.assignment_score, r.previous_grade, r.study_hours,"
            "          s.student_id, s.name, s.class_section,"
            "          ROW_NUMBER() OVER (PARTITION BY r.student_id ORDER BY p.prediction_id DESC) AS rn"
            "   FROM predictions p"
            "   JOIN academic_records r ON r.record_id = p.record_id"
            "   JOIN students s ON s.student_id = r.student_id"
            " ) t WHERE rn = 1" + where + " ORDER BY " + order
        )

    def csv_safe(v):
        s = str(v)
        return "'" + s if s[:1] in ("=", "+", "-", "@") else s

    # --------------------------------------------------------------------- auth
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = (request.form.get("username") or "").strip().lower()
            password = request.form.get("password") or ""
            user = database.get_db().execute(
                "SELECT user_id, password_hash FROM users WHERE username=?", (username,)).fetchone()
            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user_id"] = user["user_id"]
                return redirect(url_for("home"))
            flash("Invalid username or password.", "error")
        return render_template("login.html", show_demo=database.is_dev_mode(app))

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/")
    @login_required()
    def home():
        if g.user["role"] == "student":
            return redirect(url_for("my_result"))
        return redirect(url_for("dashboard"))

    # ---------------------------------------------------------------- dashboard
    @app.route("/dashboard")
    @login_required(*staff)
    def dashboard():
        db = database.get_db()
        section = request.args.get("section", "").strip()
        cls = request.args.get("cls", "").strip()
        if section and not cls and section != "Unassigned" and "-" in section:
            cls = section.split("-")[0]
        all_rows = db.execute(latest_predictions_sql()).fetchall()

        section_counts = {}
        class_counts = {}
        for r in all_rows:
            sec = r["class_section"] or "Unassigned"
            section_counts[sec] = section_counts.get(sec, 0) + 1
            if r["class_section"]:
                c_name = r["class_section"].split("-")[0]
                class_counts[c_name] = class_counts.get(c_name, 0) + 1
        section_counts = dict(sorted(section_counts.items()))
        class_counts = dict(sorted(class_counts.items()))

        if section:
            if section == "Unassigned":
                rows = [r for r in all_rows if not r["class_section"]]
                recent = db.execute(
                    database.PREDICTION_JOIN + " WHERE s.class_section='' ORDER BY p.prediction_id DESC LIMIT 8"
                ).fetchall()
            else:
                rows = [r for r in all_rows if r["class_section"] == section]
                recent = db.execute(
                    database.PREDICTION_JOIN + " WHERE s.class_section=? ORDER BY p.prediction_id DESC LIMIT 8",
                    (section,),
                ).fetchall()
        elif cls:
            rows = [r for r in all_rows if r["class_section"] == cls or r["class_section"].startswith(cls + "-")]
            recent = db.execute(
                database.PREDICTION_JOIN + " WHERE (s.class_section=? OR s.class_section LIKE ?) ORDER BY p.prediction_id DESC LIMIT 8",
                (cls, cls + "-%"),
            ).fetchall()
        else:
            rows = all_rows
            recent = db.execute(
                database.PREDICTION_JOIN + " ORDER BY p.prediction_id DESC LIMIT 8").fetchall()

        counts = {"High": 0, "Average": 0, "At-Risk": 0}
        for r in rows:
            counts[r["predicted_class"]] += 1
        total = len(rows)
        at_risk = [r for r in rows if r["predicted_class"] == "At-Risk"][:8]
        return render_template("dashboard.html", counts=counts, total=total,
                               total_all=len(all_rows), section=section, cls=cls,
                               section_counts=section_counts, class_counts=class_counts,
                               at_risk=at_risk, recent=recent,
                               accuracy=predictor.model_accuracy())

    # ----------------------------------------------------------- single predict
    @app.route("/predict", methods=["GET", "POST"])
    @login_required(*staff)
    def predict_single():
        if request.method == "POST":
            sid, name, section, clean, errors = parse_form_record(request.form)
            if errors:
                for e in errors:
                    flash(e[0].upper() + e[1:], "error")
                return render_template("predict.html", form=request.form), 400
            result = predictor.predict(clean)
            db = database.get_db()
            pid = database.save_prediction(db, g.user["user_id"], sid, name, section, clean, result)
            db.commit()
            return redirect(url_for("result", pid=pid))
        return render_template("predict.html", form={})

    def recent_batches(db, limit=20):
        return db.execute(
            "SELECT b.*, u.name AS uploader_name FROM upload_batches b"
            " LEFT JOIN users u ON u.user_id = b.uploaded_by"
            " ORDER BY b.batch_id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    # ------------------------------------------------------------- batch (CSV)
    @app.route("/upload", methods=["GET", "POST"])
    @login_required(*staff)
    def upload():
        db = database.get_db()
        if request.method == "POST":
            f = request.files.get("file")
            if not f or not f.filename:
                flash("Choose a CSV file to upload.", "error")
                return render_template("upload.html", columns=CSV_COLUMNS, batches=recent_batches(db)), 400
            try:
                text = f.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                flash("File must be UTF-8 encoded CSV.", "error")
                return render_template("upload.html", columns=CSV_COLUMNS, batches=recent_batches(db)), 400
            reader = csv.DictReader(io.StringIO(text))
            missing = [c for c in CSV_COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                flash("Missing column(s): " + ", ".join(missing), "error")
                return render_template("upload.html", columns=CSV_COLUMNS, batches=recent_batches(db)), 400

            rows = list(reader)
            if len(rows) > MAX_BATCH_ROWS:
                flash(f"Too many rows ({len(rows)}). The limit is {MAX_BATCH_ROWS} per upload.", "error")
                return render_template("upload.html", columns=CSV_COLUMNS, batches=recent_batches(db)), 400

            cur = db.execute(
                "INSERT INTO upload_batches (filename, uploaded_by) VALUES (?,?)",
                (f.filename, g.user["user_id"]),
            )
            batch_id = cur.lastrowid

            saved, rejected, sections_seen = [], [], set()
            for line_no, row in enumerate(rows, start=2):  # line 1 is the header
                sid, name, section, clean, errors = parse_form_record(row)
                if errors:
                    rejected.append({"line": line_no, "student_id": sid, "errors": "; ".join(errors)})
                    continue
                if section:
                    sections_seen.add(section)
                result = predictor.predict(clean)
                pid = database.save_prediction(
                    db, g.user["user_id"], sid, name, section, clean, result, batch_id=batch_id
                )
                saved.append({"pid": pid, "student_id": sid, "name": name,
                              "class_section": section,
                              "predicted_class": result["predicted_class"],
                              "confidence": result["confidence"]})

            db.execute(
                "UPDATE upload_batches SET saved_count=?, rejected_count=?, sections=? WHERE batch_id=?",
                (len(saved), len(rejected), ", ".join(sorted(sections_seen)), batch_id),
            )
            db.commit()
            return render_template("batch_result.html", saved=saved, rejected=rejected,
                                   batch_id=batch_id, filename=f.filename)
        return render_template("upload.html", columns=CSV_COLUMNS, batches=recent_batches(db))

    @app.route("/sample.csv")
    @login_required(*staff)
    def sample_csv():
        dataset = request.args.get("dataset", "").strip()
        files = {
            "11": "class_11_students.csv",
            "12": "class_12_students.csv",
        }
        fname = files.get(dataset, "sample_students.csv")
        path = os.path.join(BASE, "data", fname)
        with open(path, newline="") as f:
            return Response(f.read(), mimetype="text/csv",
                            headers={"Content-Disposition": f"attachment; filename={fname}"})

    # ------------------------------------------------------------------ results
    def get_prediction_or_404(pid):
        row = database.get_db().execute(
            database.PREDICTION_JOIN + " WHERE p.prediction_id=?", (pid,)).fetchone()
        if row is None:
            abort(404)
        if g.user["role"] == "student" and row["student_id"] != g.user["student_id"]:
            abort(403)
        return row

    @app.route("/result/<int:pid>")
    @login_required()
    def result(pid):
        return render_template("result.html", p=get_prediction_or_404(pid))

    @app.route("/report/<int:pid>.txt")
    @login_required()
    def report(pid):
        p = get_prediction_or_404(pid)
        text = (
            "STUDENT PERFORMANCE PREDICTION REPORT\n"
            "=====================================\n"
            f"Student      : {p['name']} ({p['student_id']})\n"
            f"Class/Section: {p['class_section'] or '-'}\n"
            f"Generated at : {p['generated_at']} UTC\n\n"
            "Inputs\n------\n"
            f"Attendance       : {p['attendance']}%\n"
            f"Assignment score : {p['assignment_score']}\n"
            f"Previous grade   : {p['previous_grade']}\n"
            f"Study hours/day  : {p['study_hours']}\n\n"
            "Prediction\n----------\n"
            f"Predicted category : {p['predicted_class']}\n"
            f"Confidence         : {p['confidence'] * 100:.1f}%\n\n"
            f"Recommendation: {p['recommendation']}\n"
        )
        return Response(text, mimetype="text/plain", headers={
            "Content-Disposition": f"attachment; filename=report_{p['student_id']}_{pid}.txt"})

    @app.route("/my-result")
    @login_required("student")
    def my_result():
        db = database.get_db()
        sid = g.user["student_id"]
        rows = db.execute(database.PREDICTION_JOIN +
                          " WHERE s.student_id=? ORDER BY p.prediction_id DESC", (sid,)).fetchall()
        return render_template("my_result.html", rows=rows)

    # ------------------------------------------------------------------ history
    @app.route("/history")
    @login_required(*staff)
    def history():
        db = database.get_db()
        category = request.args.get("category", "")
        section = request.args.get("section", "").strip()
        cls = request.args.get("cls", "").strip()
        if section and not cls and section != "Unassigned" and "-" in section:
            cls = section.split("-")[0]
        batch_id = request.args.get("batch_id", type=int)

        sql = database.PREDICTION_JOIN + " WHERE 1=1"
        args = []
        if category in ("High", "Average", "At-Risk"):
            sql += " AND p.predicted_class=?"
            args.append(category)
        if section:
            if section == "Unassigned":
                sql += " AND s.class_section=''"
            else:
                sql += " AND s.class_section=?"
                args.append(section)
        elif cls:
            sql += " AND (s.class_section=? OR s.class_section LIKE ?)"
            args.extend([cls, cls + "-%"])
        if batch_id:
            sql += " AND p.batch_id=?"
            args.append(batch_id)
        sql += " ORDER BY p.prediction_id DESC LIMIT 500"
        rows = db.execute(sql, args).fetchall()

        sec_rows = db.execute(
            "SELECT CASE WHEN s.class_section='' THEN 'Unassigned' ELSE s.class_section END AS sec,"
            " COUNT(*) AS cnt FROM predictions p"
            " JOIN academic_records r ON r.record_id=p.record_id"
            " JOIN students s ON s.student_id=r.student_id"
            " GROUP BY sec ORDER BY sec"
        ).fetchall()
        section_counts = {r["sec"]: r["cnt"] for r in sec_rows}
        class_counts = {}
        for sec, cnt in section_counts.items():
            if sec != "Unassigned":
                c_name = sec.split("-")[0]
                class_counts[c_name] = class_counts.get(c_name, 0) + cnt
        class_counts = dict(sorted(class_counts.items()))

        total_all = sum(section_counts.values())
        sections = sorted(sec for sec in section_counts if sec != "Unassigned")

        batches = recent_batches(db, limit=15)
        selected_batch = None
        if batch_id:
            selected_batch = next((b for b in batches if b["batch_id"] == batch_id), None)
            if selected_batch is None:
                selected_batch = db.execute("SELECT * FROM upload_batches WHERE batch_id=?", (batch_id,)).fetchone()

        return render_template("history.html", rows=rows, category=category,
                               section=section, cls=cls, sections=sections,
                               section_counts=section_counts, class_counts=class_counts,
                               total_all=total_all, batches=batches, batch_id=batch_id,
                               selected_batch=selected_batch)

    @app.route("/export.csv")
    @login_required(*staff)
    def export_csv():
        rows = database.get_db().execute(
            database.PREDICTION_JOIN + " ORDER BY p.prediction_id").fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["prediction_id", "student_id", "name", "class_section", "attendance",
                    "assignment_score", "previous_grade", "study_hours",
                    "predicted_class", "confidence", "recommendation", "generated_at"])
        for r in rows:
            w.writerow([r["prediction_id"], csv_safe(r["student_id"]), csv_safe(r["name"]),
                        csv_safe(r["class_section"]), r["attendance"], r["assignment_score"],
                        r["previous_grade"], r["study_hours"], r["predicted_class"],
                        r["confidence"], r["recommendation"], r["generated_at"]])
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=predictions.csv"})

    # ------------------------------------------------------------------- admin
    @app.route("/admin/users", methods=["GET", "POST"])
    @login_required("admin")
    def admin_users():
        db = database.get_db()
        if request.method == "POST":
            username = (request.form.get("username") or "").strip().lower()
            name = (request.form.get("name") or "").strip()
            password = request.form.get("password") or ""
            role = request.form.get("role")
            if role not in ("teacher", "admin"):
                flash("Role must be teacher or admin.", "error")
            elif not re.match(r"^[a-z0-9_.-]{3,30}$", username):
                flash("Username must be 3-30 characters: a-z, 0-9, '.', '_' or '-'.", "error")
            elif not name or len(password) < 8:
                flash("Name is required and the password must be at least 8 characters.", "error")
            elif db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                flash("That username already exists.", "error")
            else:
                db.execute("INSERT INTO users (username, password_hash, name, role) VALUES (?,?,?,?)",
                           (username, generate_password_hash(password), name, role))
                db.commit()
                flash(f"Account '{username}' created.", "ok")
            return redirect(url_for("admin_users"))
        users = db.execute("SELECT user_id, username, name, role FROM users ORDER BY role, username").fetchall()
        return render_template("admin_users.html", users=users)

    # --------------------------------------------------------------------- API
    @app.route("/api/predict", methods=["POST"])
    @login_required(*staff)
    def api_predict():
        """JSON endpoint (SRS: RESTful HTTP/JSON). Does not store anything."""
        data = request.get_json(silent=True) or {}
        clean, errors = predictor.validate_record(data)
        if errors:
            return jsonify(errors=errors), 400
        return jsonify(predictor.predict(clean))

    @app.route("/healthz")
    def healthz():
        """Public health check: verifies database connectivity without exposing details."""
        try:
            database.get_db().execute("SELECT 1").fetchone()
        except Exception:
            return jsonify(status="error"), 503
        return jsonify(status="ok"), 200

    # ------------------------------------------------------------------ errors
    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def http_error(e):
        if request.path.startswith("/api/"):
            return jsonify(error=e.description), e.code
        return render_template("error.html", code=e.code, message=e.description), e.code

    return app


def _seed_demo_data(app):
    """Populate initial multi-class demo data on a non-test database if any demo class is missing."""
    with app.app_context():
        db = database.get_db()
        teacher = db.execute("SELECT user_id FROM users WHERE username='teacher'").fetchone()
        uid = teacher["user_id"] if teacher else 1
        demo_files = [
            ("sample_students.csv", "STU1001"),
            ("class_11_students.csv", "STU1101"),
            ("class_12_students.csv", "STU1201"),
        ]
        changed = False
        for fname, marker_sid in demo_files:
            if db.execute("SELECT 1 FROM students WHERE student_id=?", (marker_sid,)).fetchone():
                continue
            path = os.path.join(BASE, "data", fname)
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            cur = db.execute("INSERT INTO upload_batches (filename, uploaded_by) VALUES (?,?)", (fname, uid))
            batch_id = cur.lastrowid
            saved_cnt, sections_seen = 0, set()
            for row in rows:
                sid = (row.get("student_id") or "").strip()
                name = (row.get("name") or "").strip()
                section = (row.get("class_section") or "").strip()
                clean, errors = predictor.validate_record(row)
                if not sid or not name or errors:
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
            changed = True
        if changed:
            db.commit()


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
