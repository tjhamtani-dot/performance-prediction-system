"""Validation, preprocessing, prediction and recommendation logic.

Mirrors the Java classes designed in Experiment 6:
AcademicRecord.isValid  -> validate_record
PredictionEngine.predict -> predict
ReportGenerator          -> recommendation_for / build_report
"""
import os

import joblib
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BASE, "ml", "model.joblib")

FEATURES = ["attendance", "assignment_score", "previous_grade", "study_hours"]
RANGES = {
    "attendance": (0, 100),
    "assignment_score": (0, 100),
    "previous_grade": (0, 100),
    "study_hours": (0, 24),
}

RECOMMENDATIONS = {
    "High": "Keep up the consistent performance. Consider peer-mentoring or advanced material.",
    "Average": "Increase study hours and assignment completion to move into the High category.",
    "At-Risk": "Immediate mentoring and attendance improvement recommended. "
               "Schedule a counselling session and a weekly progress check.",
}

_bundle = None


def _load():
    global _bundle
    if _bundle is None:
        if not os.path.exists(MODEL_PATH):
            from ml.train_model import train
            train()
        _bundle = joblib.load(MODEL_PATH)
    return _bundle


def validate_record(rec):
    """Return (clean_record, errors). Errors is a list of human-readable strings."""
    errors, clean = [], {}
    for f in FEATURES:
        raw = rec.get(f)
        if raw is None or str(raw).strip() == "":
            errors.append(f"{f.replace('_', ' ')} is required")
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            errors.append(f"{f.replace('_', ' ')} must be a number")
            continue
        lo, hi = RANGES[f]
        if not (lo <= val <= hi):
            errors.append(f"{f.replace('_', ' ')} must be between {lo} and {hi}")
            continue
        clean[f] = val
    return clean, errors


def recommendation_for(label):
    return RECOMMENDATIONS.get(label, "No specific recommendation available.")


def predict(clean):
    """clean: dict with the four validated features. Returns dict."""
    b = _load()
    model = b["model"]
    X = pd.DataFrame([[clean[f] for f in FEATURES]], columns=FEATURES)
    proba = model.predict_proba(X)[0]
    idx = int(proba.argmax())
    label = str(model.classes_[idx])
    return {
        "predicted_class": label,
        "confidence": round(float(proba[idx]), 4),
        "probabilities": {str(c): round(float(p), 4) for c, p in zip(model.classes_, proba)},
        "recommendation": recommendation_for(label),
    }


def model_accuracy():
    return _load().get("accuracy")
