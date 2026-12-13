"""Generate a training dataset and train the performance-prediction model.

Run:  python ml/train_model.py

The dataset is synthetic (no real student data is shipped). Labels come from a
weighted score over the four features plus noise, so the model learns the same
kind of relationship a real institutional dataset would show. Replace
data/training_data.csv with real records to retrain on real data.
"""
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_CSV = os.path.join(BASE, "data", "training_data.csv")
MODEL_PATH = os.path.join(BASE, "ml", "model.joblib")

FEATURES = ["attendance", "assignment_score", "previous_grade", "study_hours"]
LABELS = ["At-Risk", "Average", "High"]


def make_dataset(n=3000, seed=42):
    rng = np.random.default_rng(seed)
    attendance = np.clip(rng.normal(68, 22, n), 0, 100)
    assignment = np.clip(rng.normal(62, 24, n), 0, 100)
    previous = np.clip(rng.normal(60, 24, n), 0, 100)
    study = np.clip(rng.normal(2.8, 2.0, n), 0, 12)

    study_pct = np.minimum(study / 6.0, 1.0) * 100
    score = (0.30 * attendance + 0.25 * assignment
             + 0.30 * previous + 0.15 * study_pct)
    score += rng.normal(0, 4, n)  # noise so the task is not trivially separable

    label = np.where(score >= 75, "High", np.where(score >= 50, "Average", "At-Risk"))
    return pd.DataFrame({
        "attendance": attendance.round(1),
        "assignment_score": assignment.round(1),
        "previous_grade": previous.round(1),
        "study_hours": study.round(1),
        "performance": label,
    })


def train():
    df = make_dataset()
    os.makedirs(os.path.dirname(DATA_CSV), exist_ok=True)
    df.to_csv(DATA_CSV, index=False)

    X, y = df[FEATURES], df["performance"]
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y)

    model = RandomForestClassifier(n_estimators=200, max_depth=10,
                                   random_state=42, n_jobs=-1,
                                   class_weight="balanced")
    model.fit(X_tr, y_tr)

    pred = model.predict(X_te)
    acc = accuracy_score(y_te, pred)
    print(f"Test accuracy: {acc:.3f}")
    print(classification_report(y_te, pred))

    joblib.dump({"model": model, "features": FEATURES, "accuracy": acc}, MODEL_PATH)
    print("Saved model to", MODEL_PATH)
    return acc


if __name__ == "__main__":
    train()
