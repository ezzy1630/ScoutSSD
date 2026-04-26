from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg2
import psycopg2.extras


DEFAULT_DATABASE_URL = "postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar"


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    parsed = urlparse(database_url)
    if parsed.hostname == "postgres" and not Path("/.dockerenv").exists():
        netloc = parsed.netloc.replace("@postgres", "@localhost")
        database_url = urlunparse(parsed._replace(netloc=netloc))
    return database_url


@contextmanager
def get_conn():
    conn = psycopg2.connect(get_database_url())
    conn.autocommit = True
    try:
        yield conn
    finally:
        conn.close()


def fetch_all(query: str, params: tuple | None = None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchall()


def fetch_one(query: str, params: tuple | None = None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchone()


def execute(query: str, params: tuple | None = None):
    with get_conn() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())


def execute_values(query: str, rows: list[tuple]):
    if not rows:
        return
    with get_conn() as conn:
        with conn.cursor() as cursor:
            psycopg2.extras.execute_batch(cursor, query, rows)
