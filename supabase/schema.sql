-- Supabase (Postgres) schema for AI-Based Student Performance Prediction System.
-- Run this once in the Supabase SQL Editor before running scripts/load_data_to_supabase.py.

CREATE TABLE IF NOT EXISTS users (
    user_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name          TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'teacher', 'student')),
    student_id    TEXT
);

CREATE TABLE IF NOT EXISTS students (
    student_id    TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    class_section TEXT NOT NULL DEFAULT '',
    enrolled_by   BIGINT REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS academic_records (
    record_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id       TEXT NOT NULL REFERENCES students(student_id),
    attendance       DOUBLE PRECISION NOT NULL,
    assignment_score DOUBLE PRECISION NOT NULL,
    previous_grade   DOUBLE PRECISION NOT NULL,
    study_hours      DOUBLE PRECISION NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS upload_batches (
    batch_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    filename       TEXT NOT NULL,
    uploaded_by    BIGINT REFERENCES users(user_id),
    saved_count    INTEGER NOT NULL DEFAULT 0,
    rejected_count INTEGER NOT NULL DEFAULT 0,
    sections       TEXT NOT NULL DEFAULT '',
    uploaded_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    record_id       BIGINT NOT NULL REFERENCES academic_records(record_id),
    predicted_class TEXT NOT NULL,
    confidence      DOUBLE PRECISION NOT NULL,
    recommendation  TEXT NOT NULL,
    generated_by    BIGINT REFERENCES users(user_id),
    batch_id        BIGINT REFERENCES upload_batches(batch_id),
    generated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_records_student ON academic_records(student_id);
CREATE INDEX IF NOT EXISTS idx_predictions_record ON predictions(record_id);
CREATE INDEX IF NOT EXISTS idx_predictions_batch ON predictions(batch_id);
CREATE INDEX IF NOT EXISTS idx_predictions_class ON predictions(predicted_class);
CREATE INDEX IF NOT EXISTS idx_predictions_generated_at ON predictions(generated_at DESC, prediction_id DESC);
CREATE INDEX IF NOT EXISTS idx_students_section ON students(class_section);
CREATE INDEX IF NOT EXISTS idx_students_section_pattern ON students(class_section text_pattern_ops);

-- Lock down direct PostgREST access; the Flask backend connects server-side.
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE academic_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE upload_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE predictions ENABLE ROW LEVEL SECURITY;
