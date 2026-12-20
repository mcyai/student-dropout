"""python -m dropout.benchmark"""

import time

import numpy as np
import psycopg

from dropout.db import connect
from dropout.features import FEATURES
from dropout.load_data import refresh_copies

REPEATS = 50
_COLUMNS = ", ".join(["student_id", *FEATURES, "dropped_out"])


def _semester(n: int, key: str, alias: str, cast: str = "smallint") -> str:
    return f"(doc #>> '{{semesters,{n - 1},{key}}}')::{cast} AS {alias}"


JSONB_FEATURES = f"""
SELECT student_id,
       (doc->'profile'->>'age_at_enrollment')::smallint     AS age_at_enrollment,
       (doc->'application'->>'admission_grade')::float8     AS admission_grade,
       (doc->'application'->>'previous_grade')::float8      AS previous_qualification_grade,
       (doc->'application'->>'order')::smallint             AS application_order,
       (doc->'economy'->>'unemployment_rate')::float8       AS unemployment_rate,
       (doc->'economy'->>'inflation_rate')::float8          AS inflation_rate,
       (doc->'economy'->>'gdp')::float8                     AS gdp,
       {", ".join(_semester(n, k, f"sem{n}_{k}") for n in (1, 2)
                  for k in ("credited", "enrolled", "evaluations", "approved",
                            "without_evaluations"))},
       {_semester(1, "grade", "sem1_grade", "float8")}, {_semester(2, "grade", "sem2_grade", "float8")},
       doc->'profile'->>'gender'                            AS gender,
       doc->'application'->>'course'                        AS course,
       doc->'application'->>'mode'                          AS application_mode,
       doc->'profile'->>'marital_status'                    AS marital_status,
       doc->'profile'->>'nationality'                       AS nationality,
       doc->'application'->>'previous_qualification'        AS previous_qualification,
       doc->'family'->'mother'->>'qualification'            AS mother_qualification,
       doc->'family'->'father'->>'qualification'            AS father_qualification,
       doc->'family'->'mother'->>'occupation'               AS mother_occupation,
       doc->'family'->'father'->>'occupation'               AS father_occupation,
       (doc->'application'->>'evening')::boolean            AS evening_attendance,
       doc->'profile'->>'nationality' <> 'Portuguese'       AS international,
       (doc->'profile'->>'displaced')::boolean              AS displaced,
       (doc->'profile'->>'special_needs')::boolean          AS special_needs,
       (doc->'finance'->>'scholarship_holder')::boolean     AS scholarship_holder,
       (doc->'finance'->>'debtor')::boolean                 AS debtor,
       (doc->'finance'->>'tuition_fees_up_to_date')::boolean AS tuition_fees_up_to_date,
       CASE doc->>'status' WHEN 'dropout' THEN true WHEN 'graduate' THEN false END AS dropped_out
FROM student_documents
"""

TASKS = {
    "Read all model features": {
        "normalised": f"SELECT {_COLUMNS} FROM student_features",
        "flat": f"SELECT {_COLUMNS} FROM student_flat",
        "jsonb": JSONB_FEATURES,
    },
    "Filter by course and scholarship": {
        "normalised": """SELECT student_id FROM enrollments JOIN courses USING (course_id)
                         WHERE name = 'Nursing' AND scholarship_holder""",
        "flat": """SELECT student_id FROM student_flat
                   WHERE course = 'Nursing' AND scholarship_holder""",
        "jsonb": """SELECT student_id FROM student_documents
                    WHERE doc @> '{"application": {"course": "Nursing"},
                                   "finance": {"scholarship_holder": true}}'""",
    },
    "Dropout rate per course": {
        "normalised": """SELECT name, round(avg((status = 'dropout')::int), 6)
                         FROM enrollments JOIN courses USING (course_id)
                         WHERE status <> 'enrolled' GROUP BY name""",
        "flat": """SELECT course, round(avg(dropped_out::int), 6)
                   FROM student_flat WHERE dropped_out IS NOT NULL GROUP BY course""",
        "jsonb": """SELECT doc->'application'->>'course', round(avg((doc->>'status' = 'dropout')::int), 6)
                    FROM student_documents WHERE doc->>'status' <> 'enrolled' GROUP BY 1""",
    },
}


def run(conn: psycopg.Connection, repeats: int = REPEATS) -> list[tuple]:
    with conn.transaction():
        refresh_copies(conn)
    conn.autocommit = True
    conn.execute("VACUUM ANALYZE")
    try:
        results = []
        for task, queries in TASKS.items():
            answers = [sorted(conn.execute(sql).fetchall(), key=str) for sql in queries.values()]
            if not answers[0] or any(a != answers[0] for a in answers[1:]):
                raise AssertionError(f"The structures disagree on: {task}")

            timings = {structure: [] for structure in queries}
            for attempt in range(repeats + 5):
                for structure, sql in queries.items():
                    start = time.perf_counter()
                    conn.execute(sql, prepare=False).fetchall()
                    if attempt >= 5:  # warm-up
                        timings[structure].append((time.perf_counter() - start) * 1000)
            results += [(task, s, float(np.median(t)), float(np.percentile(t, 95)))
                        for s, t in timings.items()]
        with conn.cursor() as cur:
            cur.execute("TRUNCATE benchmark_results")
            cur.executemany(
                f"""INSERT INTO benchmark_results (task, structure, median_ms, p95_ms, repeats)
                    VALUES (%s, %s, %s, %s, {int(repeats)})""", results)
    finally:
        conn.autocommit = False
    return results


def main() -> None:
    with connect() as conn:
        for task, structure, median, p95 in run(conn):
            print(f"{task:34}{structure:12}median {median:7.2f} ms   p95 {p95:7.2f} ms")
        for structure, size in conn.execute("SELECT * FROM structure_sizes").fetchall():
            print(f"{'Disk space incl. indexes':34}{structure:12}{size / 1024:7.0f} kB")


if __name__ == "__main__":
    main()
