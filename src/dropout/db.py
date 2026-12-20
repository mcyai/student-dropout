import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "models"


def connect(dbname: str | None = None) -> psycopg.Connection:
    load_dotenv(PROJECT_ROOT / ".env")
    try:
        return psycopg.connect(
            host=os.environ["DB_HOST"],
            port=os.environ["DB_PORT"],
            user=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
            dbname=dbname or os.environ["DB_NAME"],
            connect_timeout=5,
        )
    except KeyError as missing:
        raise SystemExit(f"{missing} is not set. Copy .env.example to .env first.") from None


def query_frame(conn: psycopg.Connection, sql: str, params: tuple = ()) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
