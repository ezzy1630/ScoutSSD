from __future__ import annotations

import os
from pathlib import Path

import psycopg2


DEFAULT_DATABASE_URL = "postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar"


def main() -> int:
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    schema_path = Path(__file__).with_name("init.sql")
    sql = schema_path.read_text()

    conn = psycopg2.connect(database_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql)
    finally:
        conn.close()

    print(f"Applied schema from {schema_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
