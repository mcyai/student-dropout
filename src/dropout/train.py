"""python -m dropout.train"""

from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import psycopg
from psycopg.types.json import Jsonb
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, confusion_matrix, f1_score, precision_recall_curve, precision_score,
    recall_score, roc_auc_score,
)
from sklearn.model_selection import (
    GridSearchCV, StratifiedKFold, cross_val_predict, train_test_split,
)
from sklearn.pipeline import Pipeline

from dropout.db import MODEL_DIR, connect
from dropout.features import fetch_training_data, make_preprocessor
from dropout.predict import score_pending

SEED = 42

CANDIDATES = {
    "Logistic Regression": (
        LogisticRegression(max_iter=2000),
        {"model__alpha": [0.1, 1.0, 10.0, 100.0]},
    ),
    "Random Forest": (
        RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=-1),
        {"model__max_depth": [6, 10, None], "model__min_samples_leaf": [2, 5, 10]},
    ),
}


@dataclass
class Result:
    algorithm: str
    pipeline: Pipeline
    params: dict
    threshold: float
    cv_roc_auc: float
    metrics: dict[str, float]
    confusion: tuple[int, int, int, int]  # tn, fp, fn, tp
    cv_scores: pd.Series
    test_scores: pd.Series
    importance: pd.Series


def best_f1_threshold(y: pd.Series, scores: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y, scores)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    return float(thresholds[np.argmax(f1[:-1])])


def evaluate(algorithm: str, estimator, grid: dict, split: tuple) -> Result:
    x_train, x_test, y_train, y_test = split
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    pipeline = Pipeline([("prepare", make_preprocessor()), ("model", estimator)])
    search = GridSearchCV(pipeline, grid, scoring="roc_auc", cv=folds).fit(x_train, y_train)
    best = search.best_estimator_

    cv_scores = cross_val_predict(best, x_train, y_train, cv=folds, method="predict_proba")[:, 1]
    threshold = best_f1_threshold(y_train, cv_scores)

    test_scores = best.predict_proba(x_test)[:, 1]
    predicted = (test_scores >= threshold).astype(int)
    importance = permutation_importance(best, x_test, y_test, scoring="roc_auc",
                                        n_repeats=10, random_state=SEED)
    return Result(
        algorithm=algorithm,
        pipeline=best,
        params={k.removeprefix("model__"): v for k, v in search.best_params_.items()},
        threshold=threshold,
        cv_roc_auc=float(search.best_score_),
        metrics={
            "accuracy": accuracy_score(y_test, predicted),
            "precision_": precision_score(y_test, predicted),
            "recall": recall_score(y_test, predicted),
            "f1": f1_score(y_test, predicted),
            "roc_auc": roc_auc_score(y_test, test_scores),
        },
        confusion=tuple(int(n) for n in confusion_matrix(y_test, predicted).ravel()),
        cv_scores=pd.Series(cv_scores, index=x_train.index),
        test_scores=pd.Series(test_scores, index=x_test.index),
        importance=pd.Series(importance.importances_mean, index=x_test.columns),
    )


def save(conn: psycopg.Connection, result: Result, model_dir: Path) -> int:
    tn, fp, fn, tp = result.confusion
    row = {
        "algorithm": result.algorithm,
        "params": Jsonb(result.params),
        "train_rows": len(result.cv_scores),
        "test_rows": len(result.test_scores),
        "threshold": result.threshold,
        "cv_roc_auc": result.cv_roc_auc,
        **{name: float(value) for name, value in result.metrics.items()},
        "true_neg": tn, "false_pos": fp, "false_neg": fn, "true_pos": tp,
    }
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO model_runs ({', '.join(row)}) "
            f"VALUES ({', '.join(f'%({name})s' for name in row)}) RETURNING run_id", row)
        run_id = cur.fetchone()[0]

        with cur.copy("COPY predictions (run_id, student_id, dropout_probability, "
                      "predicted_dropout, source) FROM STDIN") as copy:
            for source, scores in (("cross_validation", result.cv_scores),
                                   ("test", result.test_scores)):
                for student_id, score in scores.items():
                    copy.write_row((run_id, student_id, float(score),
                                    bool(score >= result.threshold), source))

        cur.executemany(
            "INSERT INTO feature_importance (run_id, feature, importance) VALUES (%s, %s, %s)",
            [(run_id, name, float(value)) for name, value in result.importance.items()])

        model_dir.mkdir(parents=True, exist_ok=True)
        artifact = f"run_{run_id}.joblib"
        joblib.dump({"pipeline": result.pipeline, "threshold": result.threshold},
                    model_dir / artifact)
        cur.execute("UPDATE model_runs SET artifact = %s WHERE run_id = %s", (artifact, run_id))
    return run_id


def train(conn: psycopg.Connection, candidates: dict = CANDIDATES,
          model_dir: Path = MODEL_DIR) -> dict[int, Result]:
    x, y = fetch_training_data(conn)
    split = train_test_split(x, y, test_size=0.2, stratify=y, random_state=SEED)
    results = [evaluate(name, est, grid, split) for name, (est, grid) in candidates.items()]

    with conn.transaction():
        saved = {save(conn, result, model_dir): result for result in results}
        # pick by CV score
        best_id = max(saved, key=lambda run_id: saved[run_id].cv_roc_auc)
        conn.execute("UPDATE model_runs SET is_active = false WHERE is_active")
        conn.execute("UPDATE model_runs SET is_active = true WHERE run_id = %s", (best_id,))
    return saved


def main() -> None:
    with connect() as conn:
        saved = train(conn)
        scored = score_pending(conn)
        active = conn.execute("SELECT run_id FROM model_runs WHERE is_active").fetchone()[0]
        for run_id, r in saved.items():
            print(f"\nRun {run_id}: {r.algorithm} {r.params}"
                  f"{'  <- active' if run_id == active else ''}")
            print(f"  cross-validation ROC AUC {r.cv_roc_auc:.4f}, threshold {r.threshold:.3f}")
            print("  test: " + ", ".join(f"{k.rstrip('_')} {v:.4f}" for k, v in r.metrics.items()))
            print("  tn {}, fp {}, fn {}, tp {}".format(*r.confusion))
            print("  top features: " + ", ".join(r.importance.nlargest(5).index))
        print(f"\n{len(scored)} enrolled student(s) scored by the active model.")


if __name__ == "__main__":
    main()
