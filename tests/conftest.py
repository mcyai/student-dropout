import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression

from dropout.db import PROJECT_ROOT, connect
from dropout.load_data import ensure_csv, load
from dropout.train import train

TEST_DB = "dropout_test"
FAST_CANDIDATES = {
    "Logistic Regression": (LogisticRegression(max_iter=2000), {"model__alpha": [1.0]}),
    "Random Forest": (RandomForestClassifier(n_estimators=30, random_state=42),
                      {"model__max_depth": [8]}),
}


@pytest.fixture(scope="session")
def model_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("models")


@pytest.fixture(scope="session")
def trained_db(model_dir):
    with connect() as admin:
        admin.autocommit = True
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    with connect(TEST_DB) as conn:
        conn.execute((PROJECT_ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
        conn.commit()
        load(conn, ensure_csv())
        train(conn, FAST_CANDIDATES, model_dir)
    yield TEST_DB
    with connect() as admin:
        admin.autocommit = True
        admin.execute(f"DROP DATABASE {TEST_DB} WITH (FORCE)")


@pytest.fixture
def conn(trained_db):
    with connect(trained_db) as connection:
        yield connection
