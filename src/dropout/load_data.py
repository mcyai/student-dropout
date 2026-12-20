"""python -m dropout.load_data [--reset]"""

import argparse
import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

import psycopg

from dropout.db import PROJECT_ROOT, connect

CSV_PATH = PROJECT_ROOT / "data" / "raw" / "students.csv"
ZIP_URL = ("https://archive.ics.uci.edu/static/public/697/"
           "predict+students+dropout+and+academic+success.zip")
CSV_SHA256 = "3ef126de5cefff26eb11fbb4237f1a1401cb64b488e2f1d598c23cedeb4c45ae"

RAW_COLUMNS = (
    "marital_status, application_mode, application_order, course, daytime_attendance, "
    "previous_qualification, previous_qualification_grade, nationality, mother_qualification, "
    "father_qualification, mother_occupation, father_occupation, admission_grade, displaced, "
    "special_needs, debtor, tuition_fees_up_to_date, gender, scholarship_holder, "
    "age_at_enrollment, international, sem1_credited, sem1_enrolled, sem1_evaluations, "
    "sem1_approved, sem1_grade, sem1_without_evaluations, sem2_credited, sem2_enrolled, "
    "sem2_evaluations, sem2_approved, sem2_grade, sem2_without_evaluations, "
    "unemployment_rate, inflation_rate, gdp, target")

# attendance comes from course, international from nationality
DERIVABLE_CHECK = """
SELECT count(*) FROM staging.students_raw r
JOIN courses c ON c.course_id = r.course::smallint
WHERE (r.daytime_attendance = '0') <> c.evening
   OR (r.international = '1') <> (r.nationality <> '1')
"""

INSERT_ECONOMY = """
INSERT INTO economic_periods (unemployment_rate, inflation_rate, gdp)
SELECT DISTINCT unemployment_rate::numeric, inflation_rate::numeric, gdp::numeric
FROM staging.students_raw ORDER BY 1
"""

INSERT_STUDENTS = """
INSERT INTO students (student_id, gender, age_at_enrollment, marital_status_id, nationality_id,
                      displaced, special_needs, mother_qualification_id, father_qualification_id,
                      mother_occupation_id, father_occupation_id)
SELECT row_no, CASE gender WHEN '1' THEN 'Male' WHEN '0' THEN 'Female' END,
       age_at_enrollment::smallint, marital_status::smallint, nationality::smallint,
       displaced = '1', special_needs = '1',
       mother_qualification::smallint, father_qualification::smallint,
       mother_occupation::smallint, father_occupation::smallint
FROM staging.students_raw
"""

INSERT_ENROLLMENTS = """
INSERT INTO enrollments (student_id, course_id, application_mode_id, application_order,
                         previous_qualification_id, previous_qualification_grade,
                         admission_grade, economic_period_id, scholarship_holder, debtor,
                         tuition_fees_up_to_date, status)
SELECT r.row_no, r.course::smallint, r.application_mode::smallint, r.application_order::smallint,
       r.previous_qualification::smallint, r.previous_qualification_grade::numeric,
       r.admission_grade::numeric, ep.economic_period_id,
       r.scholarship_holder = '1', r.debtor = '1', r.tuition_fees_up_to_date = '1',
       lower(r.target)
FROM staging.students_raw r
JOIN economic_periods ep ON ep.unemployment_rate = r.unemployment_rate::numeric
                        AND ep.inflation_rate = r.inflation_rate::numeric
                        AND ep.gdp = r.gdp::numeric
"""

# 2 rows per student, grade 0 -> NULL
INSERT_SEMESTERS = """
INSERT INTO semester_results (student_id, semester, units_credited, units_enrolled, evaluations,
                              units_approved, units_without_evaluations, grade_average)
SELECT r.row_no, v.semester, v.credited::smallint, v.enrolled::smallint, v.evaluations::smallint,
       v.approved::smallint, v.without::smallint, NULLIF(v.grade::numeric, 0)
FROM staging.students_raw r
CROSS JOIN LATERAL (VALUES
    (1, r.sem1_credited, r.sem1_enrolled, r.sem1_evaluations, r.sem1_approved,
        r.sem1_without_evaluations, r.sem1_grade),
    (2, r.sem2_credited, r.sem2_enrolled, r.sem2_evaluations, r.sem2_approved,
        r.sem2_without_evaluations, r.sem2_grade)
) AS v (semester, credited, enrolled, evaluations, approved, without, grade)
"""

INSERT_DOCUMENTS = """
INSERT INTO student_documents (student_id, doc)
SELECT f.student_id, jsonb_build_object(
    'profile', jsonb_build_object('gender', f.gender, 'age_at_enrollment', f.age_at_enrollment,
                                  'marital_status', f.marital_status, 'nationality', f.nationality,
                                  'displaced', f.displaced, 'special_needs', f.special_needs),
    'family', jsonb_build_object(
        'mother', jsonb_build_object('qualification', f.mother_qualification,
                                     'occupation', f.mother_occupation),
        'father', jsonb_build_object('qualification', f.father_qualification,
                                     'occupation', f.father_occupation)),
    'application', jsonb_build_object('course', f.course, 'evening', f.evening_attendance,
                                      'mode', f.application_mode, 'order', f.application_order,
                                      'previous_qualification', f.previous_qualification,
                                      'previous_grade', f.previous_qualification_grade,
                                      'admission_grade', f.admission_grade),
    'finance', jsonb_build_object('scholarship_holder', f.scholarship_holder, 'debtor', f.debtor,
                                  'tuition_fees_up_to_date', f.tuition_fees_up_to_date),
    'economy', jsonb_build_object('unemployment_rate', f.unemployment_rate,
                                  'inflation_rate', f.inflation_rate, 'gdp', f.gdp),
    'semesters', (SELECT jsonb_agg(jsonb_build_object(
                      'semester', s.semester, 'credited', s.units_credited,
                      'enrolled', s.units_enrolled, 'evaluations', s.evaluations,
                      'approved', s.units_approved, 'without_evaluations', s.units_without_evaluations,
                      'grade', s.grade_average) ORDER BY s.semester)
                  FROM semester_results s WHERE s.student_id = f.student_id),
    'status', f.status)
FROM student_features f
"""


def refresh_copies(conn: psycopg.Connection) -> None:
    conn.execute("TRUNCATE student_documents")
    conn.execute(INSERT_DOCUMENTS)
    conn.execute("REFRESH MATERIALIZED VIEW student_flat")


def ensure_csv(path: Path = CSV_PATH) -> Path:
    if not path.exists():
        print(f"Downloading {ZIP_URL}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(ZIP_URL, timeout=60) as response:
            archive = zipfile.ZipFile(io.BytesIO(response.read()))
        path.write_bytes(archive.read("data.csv"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != CSV_SHA256:
        raise SystemExit(f"{path} is not the expected dataset (sha256 {digest}).")
    return path


def load(conn: psycopg.Connection, csv_path: Path, reset: bool = False) -> dict[str, int]:
    with conn.transaction(), conn.cursor() as cur:
        if reset:
            cur.execute("TRUNCATE students, economic_periods, model_runs, benchmark_results "
                        "RESTART IDENTITY CASCADE")
        elif cur.execute("SELECT EXISTS (SELECT FROM students)").fetchone()[0]:
            raise SystemExit("The database already holds students. Use --reset to start over.")

        cur.execute("TRUNCATE staging.students_raw RESTART IDENTITY")
        copy_sql = (f"COPY staging.students_raw ({RAW_COLUMNS}) "
                    "FROM STDIN WITH (FORMAT csv, DELIMITER ';', HEADER true)")
        with cur.copy(copy_sql) as copy:
            copy.write(csv_path.read_bytes())

        if cur.execute(DERIVABLE_CHECK).fetchone()[0]:
            raise SystemExit("Attendance or international status does not follow from "
                             "course and nationality. The schema would lose information.")
        for statement in (INSERT_ECONOMY, INSERT_STUDENTS, INSERT_ENROLLMENTS, INSERT_SEMESTERS):
            cur.execute(statement)
        cur.execute("SELECT setval(pg_get_serial_sequence('students', 'student_id'), "
                    "(SELECT max(student_id) FROM students))")
        refresh_copies(conn)

        tables = ("staging.students_raw", "students", "enrollments", "semester_results",
                  "economic_periods", "student_documents", "student_flat")
        counts = {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}

    conn.autocommit = True
    conn.execute("VACUUM ANALYZE")
    conn.autocommit = False
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Load the CSV into PostgreSQL")
    parser.add_argument("--reset", action="store_true",
                        help="delete all students and model output first")
    args = parser.parse_args()
    with connect() as conn:
        for table, rows in load(conn, ensure_csv(), reset=args.reset).items():
            print(f"{table:24}{rows:>8,} rows")


if __name__ == "__main__":
    main()
