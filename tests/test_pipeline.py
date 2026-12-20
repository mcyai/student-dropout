import functools

import psycopg
import pytest
from streamlit.testing.v1 import AppTest

import dropout.predict
from dropout import benchmark
from dropout.db import PROJECT_ROOT
from dropout.features import FEATURES, fetch_training_data
from dropout.load_data import ensure_csv, load
from dropout.predict import score_pending
from dropout.students import NewStudent, Semester, add_student

STUDENTS = 4424
KNOWN_OUTCOME = 1421 + 2209


def one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


def new_student(**changes):
    values = dict(course="Management", gender="Male", age_at_enrollment=20,
                  admission_grade=120.0, previous_qualification_grade=125.0,
                  scholarship_holder=False, debtor=True, tuition_fees_up_to_date=False,
                  first=Semester(6, 7, 2, 11.0), second=Semester(6, 6, 1, 10.5))
    return NewStudent(**(values | changes))


def test_every_student_is_loaded(conn):
    counts = dict(conn.execute("SELECT status, count(*) FROM enrollments "
                               f"WHERE student_id <= {STUDENTS} GROUP BY status").fetchall())
    assert counts == {"dropout": 1421, "graduate": 2209, "enrolled": 794}
    assert one(conn, f"SELECT count(*) FROM semester_results WHERE student_id <= {STUDENTS}") == 2 * STUDENTS
    assert one(conn, "SELECT count(*) FROM economic_periods") == 10


def test_dropped_columns_follow_from_course_and_nationality(conn):
    disagree = one(conn, """
        SELECT count(*) FROM staging.students_raw r JOIN student_features f ON f.student_id = r.row_no
        WHERE f.evening_attendance <> (r.daytime_attendance = '0')
           OR f.international <> (r.international = '1')""")
    assert disagree == 0


def test_average_grade_is_null_exactly_when_nothing_was_passed(conn):
    assert one(conn, "SELECT count(*) FROM semester_results "
                     "WHERE (grade_average IS NULL) <> (units_approved = 0)") == 0
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE semester_results SET grade_average = 12 WHERE (student_id, semester) = "
                     "(SELECT student_id, semester FROM semester_results WHERE units_approved = 0 LIMIT 1)")
    conn.rollback()


def test_second_load_does_not_overwrite(conn):
    with pytest.raises(SystemExit, match="already holds students"):
        load(conn, ensure_csv())


def test_outcome_is_not_an_input(conn):
    x, y = fetch_training_data(conn)
    assert len(x) == KNOWN_OUTCOME
    assert list(x.columns) == FEATURES and "dropped_out" not in x
    assert y.sum() == 1421


def test_every_run_saved_a_prediction_for_every_student_with_an_outcome(conn):
    counts = conn.execute(
        "SELECT run_id, source, count(*) FROM predictions WHERE source <> 'live' "
        "GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    assert counts == [(1, "cross_validation", 2904), (1, "test", 726),
                      (2, "cross_validation", 2904), (2, "test", 726)]


def test_stored_metrics_match_the_stored_predictions(conn):
    rows = conn.execute("""
        SELECT r.accuracy, avg((p.predicted_dropout = (e.status = 'dropout'))::int)::float8,
               r.recall, (avg(p.predicted_dropout::int) FILTER (WHERE e.status = 'dropout'))::float8,
               r.roc_auc
        FROM model_runs r JOIN predictions p USING (run_id) JOIN enrollments e USING (student_id)
        WHERE p.source = 'test' GROUP BY r.run_id""").fetchall()
    assert len(rows) == 2
    for accuracy, sql_accuracy, recall, sql_recall, roc_auc in rows:
        assert accuracy == pytest.approx(sql_accuracy)
        assert recall == pytest.approx(sql_recall)
        assert roc_auc > 0.85


def test_best_cross_validation_score_is_the_active_model(conn):
    active = conn.execute("SELECT cv_roc_auc FROM model_runs WHERE is_active").fetchall()
    assert active == [(one(conn, "SELECT max(cv_roc_auc) FROM model_runs"),)]


def test_enrolled_and_new_students_are_scored_once(conn, model_dir):
    assert len(score_pending(conn, model_dir)) == 794
    risky = add_student(conn, new_student())
    safe = add_student(conn, new_student(
        tuition_fees_up_to_date=True, debtor=False, scholarship_holder=True,
        first=Semester(6, 6, 6, 14.0), second=Semester(6, 6, 6, 14.5)))
    scores = score_pending(conn, model_dir)
    assert set(scores.index) == {risky, safe}
    assert scores[risky] > 0.5 > 0.2 > scores[safe]
    stored = one(conn, "SELECT dropout_probability FROM predictions WHERE student_id = %s", (risky,))
    assert stored == pytest.approx(scores[risky])
    assert score_pending(conn, model_dir).empty


def test_student_who_passed_nothing_has_no_average(conn, model_dir):
    student_id = add_student(conn, new_student(first=Semester(6, 3, 0), second=Semester(6, 0, 0)))
    assert one(conn, "SELECT count(*) FROM semester_results WHERE student_id = %s "
                     "AND grade_average IS NULL", (student_id,)) == 2
    assert 0 <= score_pending(conn, model_dir)[student_id] <= 1


@pytest.mark.parametrize("semester", [
    Semester(5, 8, 6, 12.0),   # passed > enrolled
    Semester(6, 8, 0, 12.0),   # grade without passed unit
    Semester(6, 2, 4, 12.0),   # passed > exams
])
def test_impossible_semesters_are_rejected(conn, semester):
    before = one(conn, "SELECT count(*) FROM students")
    with pytest.raises(ValueError):
        add_student(conn, new_student(first=semester))
    assert one(conn, "SELECT count(*) FROM students") == before


def test_all_storage_structures_give_the_same_answers(conn):
    conn.commit()
    results = benchmark.run(conn, repeats=1)
    assert len(results) == 9
    assert one(conn, "SELECT count(*) FROM benchmark_results") == 9


def test_dashboard_saves_and_lists_a_new_student(trained_db, model_dir, monkeypatch):
    monkeypatch.setenv("DB_NAME", trained_db)
    monkeypatch.setattr(dropout.predict, "score_pending",
                        functools.partial(score_pending, model_dir=model_dir))
    app = AppTest.from_file(str(PROJECT_ROOT / "src" / "dropout" / "dashboard.py"),
                            default_timeout=60).run()
    assert not app.exception and not app.error
    before = int(app.metric[0].value.replace(",", ""))
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert int(app.metric[0].value.replace(",", "")) == before + 1
    assert any(m.label.startswith("Dropout probability of student") for m in app.metric)
