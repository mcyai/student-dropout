import pandas as pd
import psycopg
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from dropout.db import query_frame

SEMESTER = ["credited", "enrolled", "evaluations", "approved", "without_evaluations"]
NUMERIC = ["age_at_enrollment", "admission_grade", "previous_qualification_grade",
           "application_order", "unemployment_rate", "inflation_rate", "gdp",
           *[f"sem{n}_{c}" for n in (1, 2) for c in SEMESTER]]
GRADES = ["sem1_grade", "sem2_grade"]
CATEGORICAL = ["gender", "course", "application_mode", "marital_status", "nationality",
               "previous_qualification", "mother_qualification", "father_qualification",
               "mother_occupation", "father_occupation"]
BOOLEAN = ["evening_attendance", "international", "displaced", "special_needs",
           "scholarship_holder", "debtor", "tuition_fees_up_to_date"]
FEATURES = NUMERIC + GRADES + CATEGORICAL + BOOLEAN

_COLUMNS = ", ".join(["student_id", *FEATURES, "dropped_out"])

# dropout or graduate only
TRAINING_QUERY = (
    f"SELECT {_COLUMNS} FROM student_features WHERE dropped_out IS NOT NULL ORDER BY student_id"
)
PENDING_QUERY = f"""
SELECT {_COLUMNS} FROM student_features f
WHERE NOT EXISTS (SELECT FROM predictions p
                  WHERE p.run_id = %s AND p.student_id = f.student_id)
ORDER BY student_id
"""


def prepare(rows: pd.DataFrame) -> pd.DataFrame:
    frame = rows.set_index("student_id")[FEATURES]
    return frame.astype({c: "float64" for c in NUMERIC + GRADES + BOOLEAN})


def fetch_training_data(conn: psycopg.Connection) -> tuple[pd.DataFrame, pd.Series]:
    rows = query_frame(conn, TRAINING_QUERY)
    if rows.empty:
        raise SystemExit("No students in the database. Run: python -m dropout.load_data")
    return prepare(rows), rows.set_index("student_id")["dropped_out"].astype(int)


def make_preprocessor() -> ColumnTransformer:
    # no grade = no passed unit -> 0
    grades = make_pipeline(SimpleImputer(strategy="constant", fill_value=0.0), StandardScaler())
    numeric = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
    return ColumnTransformer([
        ("numeric", numeric, NUMERIC),
        ("grades", grades, GRADES),
        ("categorical", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10),
         CATEGORICAL),
        ("boolean", "passthrough", BOOLEAN),
    ])
