"""python -m dropout.predict"""

from pathlib import Path

import joblib
import pandas as pd
import psycopg

from dropout.db import MODEL_DIR, connect, query_frame
from dropout.features import PENDING_QUERY, prepare


def score_pending(conn: psycopg.Connection, model_dir: Path = MODEL_DIR) -> pd.Series:
    active = conn.execute("SELECT run_id, artifact FROM model_runs WHERE is_active").fetchone()
    if active is None:
        raise RuntimeError("No trained model yet. Run: python -m dropout.train")
    run_id, artifact = active
    path = model_dir / artifact
    if not path.exists():
        raise RuntimeError(f"{path} is missing. Run: python -m dropout.train")

    rows = query_frame(conn, PENDING_QUERY, (run_id,))
    if rows.empty:
        return pd.Series(dtype=float)

    model = joblib.load(path)
    features = prepare(rows)
    scores = pd.Series(model["pipeline"].predict_proba(features)[:, 1], index=features.index)
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO predictions (run_id, student_id, dropout_probability,
                                        predicted_dropout, source)
               VALUES (%s, %s, %s, %s, 'live')""",
            [(run_id, int(student_id), float(score), bool(score >= model["threshold"]))
             for student_id, score in scores.items()])
    return scores


def main() -> None:
    with connect() as conn:
        scores = score_pending(conn)
        print(f"{len(scores)} student(s) scored and saved.")
        for student_id, score in scores.head(20).items():
            print(f"  student {student_id}  {score:.1%}")


if __name__ == "__main__":
    main()
