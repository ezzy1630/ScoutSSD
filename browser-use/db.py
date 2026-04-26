from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg2
import psycopg2.extras
import psycopg2.pool


DEFAULT_DATABASE_URL = "postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar"

_pool: psycopg2.pool.ThreadedConnectionPool | None = None


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    parsed = urlparse(database_url)
    if parsed.hostname == "postgres" and not Path("/.dockerenv").exists():
        netloc = parsed.netloc.replace("@postgres", "@localhost")
        database_url = urlunparse(parsed._replace(netloc=netloc))
    return database_url


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        min_conn = int(os.getenv("SCOUTSCHOLAR_DB_POOL_MIN", "2"))
        max_conn = int(os.getenv("SCOUTSCHOLAR_DB_POOL_MAX", "10"))
        _pool = psycopg2.pool.ThreadedConnectionPool(min_conn, max_conn, get_database_url())
    return _pool


@contextmanager
def get_conn():
    pool = _get_pool()
    conn = pool.getconn()
    conn.autocommit = True
    try:
        yield conn
    finally:
        pool.putconn(conn)


@contextmanager
def transaction():
    pool = _get_pool()
    conn = pool.getconn()
    conn.autocommit = False
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
        pool.putconn(conn)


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


def execute_values(query: str, rows: list[tuple], *, template: str | None = None, page_size: int = 100):
    if not rows:
        return
    with get_conn() as conn:
        with conn.cursor() as cursor:
            psycopg2.extras.execute_values(cursor, query, rows, template=template, page_size=page_size)
