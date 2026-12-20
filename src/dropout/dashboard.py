"""streamlit run src/dropout/dashboard.py"""

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

from dropout.db import connect, query_frame
from dropout.predict import score_pending
from dropout.students import NewStudent, Semester, add_student

BLUE = "#257de0"
INK = "#191919"
GRID = "#e7e7e7"
RISK_LABEL = {"high": "🔴 High", "medium": "🟠 Medium", "low": "🟢 Low"}

CURRENT_STUDENTS = """
SELECT p.student_id, p.dropout_probability, p.risk_level, f.course,
       f.sem1_approved + f.sem2_approved AS units_passed,
       f.sem1_enrolled + f.sem2_enrolled AS units_enrolled,
       f.tuition_fees_up_to_date, f.scholarship_holder
FROM predictions p
JOIN model_runs r       USING (run_id)
JOIN student_features f USING (student_id)
WHERE r.is_active AND f.status = 'enrolled'
ORDER BY p.dropout_probability DESC
"""

RISK_CHECK = """
SELECT p.risk_level, count(*) AS students, avg((e.status = 'dropout')::int)::float8 AS dropout_rate
FROM predictions p
JOIN model_runs r  USING (run_id)
JOIN enrollments e USING (student_id)
WHERE r.is_active AND p.source = 'test'
GROUP BY p.risk_level
"""
MODEL_RUNS = """
SELECT run_id, algorithm, is_active, accuracy, precision_ AS precision, recall, f1, roc_auc,
       cv_roc_auc, threshold, true_neg, false_pos, false_neg, true_pos, train_rows, test_rows,
       trained_at
FROM model_runs ORDER BY run_id DESC
"""


def label(name: str) -> str:
    return name.replace("_", " ").capitalize()


def bar_chart(data: pd.DataFrame, value: str, category: str, title: str, fmt: str,
              order: list[str] | None = None) -> alt.LayerChart:
    base = alt.Chart(data).encode(
        x=alt.X(f"{value}:Q", title=title,
                axis=alt.Axis(format=fmt, grid=True, gridColor=GRID, tickCount=5),
                scale=alt.Scale(domain=[min(0, data[value].min()), data[value].max() * 1.15])),
        y=alt.Y(f"{category}:N", title=None, sort=order or "-x",
                axis=alt.Axis(labelLimit=220, ticks=False, domain=False)),
        tooltip=[alt.Tooltip(f"{category}:N", title="Name"),
                 alt.Tooltip(f"{value}:Q", title=title, format=fmt)],
    )
    bars = base.mark_bar(color=BLUE, size=18, cornerRadiusEnd=4)
    text = base.mark_text(align="left", dx=5, color=INK).encode(text=alt.Text(f"{value}:Q", format=fmt))
    return (bars + text).properties(height=32 * len(data) + 70)


def show_students(conn: psycopg.Connection) -> None:
    students = query_frame(conn, CURRENT_STUDENTS)
    high = students[students["risk_level"] == "high"]
    left, middle, right = st.columns(3)
    left.metric("Students still enrolled", f"{len(students):,}")
    middle.metric("High risk", f"{len(high):,}")
    right.metric("High risk and behind on fees", f"{(~high['tuition_fees_up_to_date']).sum():,}")

    risk_col, course_col = st.columns(2)
    risks = risk_col.multiselect("Risk level", list(RISK_LABEL), default=["high"],
                                 format_func=RISK_LABEL.get)
    courses = course_col.multiselect("Course", sorted(students["course"].unique()),
                                     placeholder="All courses")
    shown = students[students["risk_level"].isin(risks)] if risks else students
    if courses:
        shown = shown[shown["course"].isin(courses)]

    st.caption(f"{len(shown):,} students still enrolled, most likely to drop out first")
    st.dataframe(
        shown.assign(risk_level=shown["risk_level"].map(RISK_LABEL),
                     dropout_probability=shown["dropout_probability"] * 100),
        hide_index=True, width="stretch", height=430,
        column_config={
            "student_id": "Student",
            "dropout_probability": st.column_config.ProgressColumn(
                "Dropout probability", min_value=0, max_value=100, format="%.1f%%"),
            "risk_level": "Risk", "course": "Course",
            "units_passed": "Units passed (year 1)", "units_enrolled": "Units enrolled (year 1)",
            "tuition_fees_up_to_date": "Fees paid", "scholarship_holder": "Scholarship",
        })


def semester_inputs(column, title: str, enrolled: int, exams: int, passed: int,
                    grade: float) -> Semester:
    column.markdown(f"**{title}**")
    enrolled = column.number_input("Units enrolled", 0, 30, enrolled, key=f"{title}e")
    exams = column.number_input("Exams taken", 0, 50, exams, key=f"{title}x")
    passed = column.number_input("Units passed", 0, 30, passed, key=f"{title}p")
    grade = column.number_input("Average grade of passed units (0-20)", 0.0, 20.0, grade,
                                step=0.5, key=f"{title}g")
    return Semester(enrolled=int(enrolled), evaluations=int(exams), approved=int(passed),
                    grade=float(grade) if passed else None)


def show_new_student(conn: psycopg.Connection) -> None:
    courses = query_frame(conn, "SELECT name FROM courses ORDER BY name")
    with st.form("new_student"):
        left, middle, right = st.columns(3)
        course = left.selectbox("Course", courses["name"],
                                index=int(courses.index[courses["name"] == "Management"][0]))
        gender = left.selectbox("Gender", ["Female", "Male"], index=1)
        age = left.number_input("Age at enrolment", 16, 70, 20)
        admission = left.number_input("Admission grade (0-200)", 0.0, 200.0, 120.0, step=1.0)
        previous = left.number_input("Previous school grade (0-200)", 0.0, 200.0, 125.0, step=1.0)
        first = semester_inputs(middle, "1st semester", 6, 7, 2, 11.0)
        second = semester_inputs(right, "2nd semester", 6, 6, 1, 10.5)
        a, b, c, d = st.columns(4)
        fees = a.checkbox("Tuition fees up to date", value=False)
        debtor = b.checkbox("Owes the school money", value=True)
        scholarship = c.checkbox("Scholarship holder")
        displaced = d.checkbox("Lives away from home")
        submitted = st.form_submit_button("Save student and predict", type="primary")

    if submitted:
        student = NewStudent(
            course=course, gender=gender, age_at_enrollment=int(age),
            admission_grade=float(admission), previous_qualification_grade=float(previous),
            scholarship_holder=scholarship, debtor=debtor, tuition_fees_up_to_date=fees,
            displaced=displaced, first=first, second=second)
        try:
            student_id = add_student(conn, student)
            score_pending(conn)
        except (ValueError, RuntimeError) as problem:
            st.error(str(problem))
            return
        # commit before rerun
        conn.commit()
        st.session_state["saved_student"] = student_id
        st.rerun()

    if "saved_student" in st.session_state:
        show_saved_prediction(conn, st.session_state["saved_student"])


def show_saved_prediction(conn: psycopg.Connection, student_id: int) -> None:
    saved = query_frame(conn, """
        SELECT p.student_id, r.algorithm, p.dropout_probability, p.predicted_dropout,
               p.risk_level, p.source, p.predicted_at
        FROM predictions p JOIN model_runs r USING (run_id)
        WHERE r.is_active AND p.student_id = %s""", (student_id,))
    if saved.empty:
        return
    row = saved.iloc[0]
    left, right = st.columns(2)
    left.metric(f"Dropout probability of student {student_id}", f"{row['dropout_probability']:.1%}")
    right.metric("Risk level", RISK_LABEL[row["risk_level"]])
    st.caption("The row now stored in the predictions table")
    st.dataframe(saved, hide_index=True, width="stretch")


def show_model(conn: psycopg.Connection) -> None:
    runs = query_frame(conn, MODEL_RUNS)
    active = runs[runs["is_active"]].iloc[0]
    st.subheader(f"Active model: {active['algorithm']}")
    for column, name in zip(st.columns(5), ("accuracy", "precision", "recall", "f1", "roc_auc")):
        column.metric({"f1": "F1 score", "roc_auc": "ROC AUC"}.get(name, label(name)),
                      f"{active[name]:.3f}")
    baseline = (active["true_neg"] + active["false_pos"]) / active["test_rows"]
    st.caption(f"Measured on {active['test_rows']:,} students the model never saw. "
               f"Always answering \"graduates\" would reach an accuracy of {baseline:.3f} "
               "and find no student who drops out.")

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**What the model relies on**")
        importance = query_frame(
            conn, """SELECT feature, importance FROM feature_importance WHERE run_id = %s
                     ORDER BY importance DESC LIMIT 8""", (int(active["run_id"]),))
        importance["feature"] = importance["feature"].map(label)
        st.altair_chart(bar_chart(importance, "importance", "feature",
                                  "Drop in ROC AUC when the column is shuffled", ".3f"),
                        width="stretch")
    with right:
        st.markdown("**Do the risk levels mean anything?**")
        check = query_frame(conn, RISK_CHECK)
        check["risk"] = check["risk_level"].map(label)
        st.altair_chart(bar_chart(check, "dropout_rate", "risk",
                                  "Share of test students who really dropped out", ".0%",
                                  order=["High", "Medium", "Low"]), width="stretch")
        st.markdown("**Confusion matrix**")
        st.dataframe(pd.DataFrame(
            {"Predicted: graduates": [active["true_neg"], active["false_neg"]],
             "Predicted: drops out": [active["false_pos"], active["true_pos"]]},
            index=["Really graduated", "Really dropped out"]), width="stretch")

    st.markdown("**All training runs**")
    st.dataframe(runs.drop(columns=["true_neg", "false_pos", "false_neg", "true_pos"]),
                 hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.3f") for c in
                                ("accuracy", "precision", "recall", "f1", "roc_auc",
                                 "cv_roc_auc", "threshold")})


def show_structures(conn: psycopg.Connection) -> None:
    results = query_frame(
        conn, """SELECT task, structure, median_ms, p95_ms, repeats
                 FROM benchmark_results ORDER BY benchmark_id""")
    if results.empty:
        st.info("No measurements yet. Run: python -m dropout.benchmark")
        return
    names = {"normalised": "Normalised tables", "flat": "One flat table", "jsonb": "JSONB documents"}
    results["name"] = results["structure"].map(names)
    st.caption(f"Median of {results['repeats'].iloc[0]} runs per query. Each structure returns "
               "the same rows, so the model's predictions do not depend on it; only time does. "
               "The scales differ between charts.")
    for column, (task, group) in zip(st.columns(3, gap="large"),
                                     results.groupby("task", sort=False)):
        with column:
            st.markdown(f"**{task}**")
            st.altair_chart(bar_chart(group, "median_ms", "name", "Milliseconds", ".2f",
                                      order=list(names.values())), width="stretch")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Disk space, indexes included**")
        sizes = query_frame(conn, "SELECT structure, bytes / 1048576.0::float8 AS mb "
                                  "FROM structure_sizes")
        sizes["name"] = sizes["structure"].map(names)
        st.altair_chart(bar_chart(sizes, "mb", "name", "Megabytes", ".1f",
                                  order=list(names.values())), width="stretch")
    with right:
        st.markdown("**All measurements**")
        st.dataframe(results[["task", "name", "median_ms", "p95_ms"]], hide_index=True,
                     width="stretch",
                     column_config={"task": "Query", "name": "Structure",
                                    "median_ms": st.column_config.NumberColumn("Median (ms)", format="%.2f"),
                                    "p95_ms": st.column_config.NumberColumn("p95 (ms)", format="%.2f")})


def main() -> None:
    st.set_page_config(page_title="Student dropout", page_icon="🎓", layout="wide")
    st.title("Student dropout")
    try:
        conn = connect()
    except psycopg.OperationalError:
        st.error("The database is not answering. Start it with: docker compose up -d --wait")
        return
    with conn:
        if not conn.execute("SELECT EXISTS (SELECT FROM model_runs WHERE is_active)").fetchone()[0]:
            st.info("No trained model yet. Run: python -m dropout.train")
            return
        pages = {"At-risk students": show_students, "New student": show_new_student,
                 "Model": show_model, "Data structure": show_structures}
        for tab, show in zip(st.tabs(list(pages)), pages.values()):
            with tab:
                show(conn)


if __name__ == "__main__":
    main()
