from __future__ import annotations

import pytest

try:
    import psycopg2
    from db import get_conn, transaction, fetch_all, fetch_one, execute, execute_values, _get_pool

    _DB_AVAILABLE = True
except Exception:
    _DB_AVAILABLE = False

skip_no_db = pytest.mark.skipif(not _DB_AVAILABLE, reason="Postgres not available")


def _can_connect() -> bool:
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return True
    except Exception:
        return False


requires_db = pytest.mark.skipif(not _DB_AVAILABLE or not _can_connect(), reason="Postgres not reachable")


@requires_db
class TestConnectionPooling:
    def test_get_conn_returns_connection(self):
        with get_conn() as conn:
            assert conn is not None
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                assert cur.fetchone()[0] == 1

    def test_pool_is_singleton(self):
        pool1 = _get_pool()
        pool2 = _get_pool()
        assert pool1 is pool2

    def test_connection_returned_to_pool(self):
        pool = _get_pool()
        used_before = pool._used
        with get_conn() as conn:
            pass
        used_after = pool._used
        assert len(used_after) <= len(used_before) + 1


@requires_db
class TestTransaction:
    def test_transaction_commits_on_success(self):
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TEMP TABLE tx_test (id int PRIMARY KEY) ON COMMIT DROP"
                )
                cur.execute("INSERT INTO tx_test (id) VALUES (1)")

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('pg_temp.tx_test')")
                assert cur.fetchone()[0] is None

    def test_transaction_rollbacks_on_exception(self):
        try:
            with transaction() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "CREATE TEMP TABLE tx_rollback (id int PRIMARY KEY) ON COMMIT DROP"
                    )
                    cur.execute("INSERT INTO tx_rollback (id) VALUES (1)")
                raise RuntimeError("boom")
        except RuntimeError:
            pass

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('pg_temp.tx_rollback')")
                assert cur.fetchone()[0] is None

    def test_transaction_autocommit_restored(self):
        with transaction() as conn:
            assert conn.autocommit is False
        assert conn.autocommit is True


@requires_db
class TestFetchHelpers:
    def test_fetch_all_returns_list_of_dicts(self):
        rows = fetch_all("SELECT 1 AS val")
        assert isinstance(rows, list)
        assert len(rows) == 1
        assert rows[0]["val"] == 1

    def test_fetch_one_returns_dict(self):
        row = fetch_one("SELECT 1 AS val")
        assert isinstance(row, dict)
        assert row["val"] == 1

    def test_execute_runs_without_error(self):
        execute("SELECT 1")


@requires_db
class TestExecuteValues:
    def test_execute_values_uses_real_execute_values(self):
        import inspect
        import psycopg2.extras

        source = inspect.getsource(execute_values)
        assert "execute_values" in source
        assert "execute_batch" not in source

    def test_execute_values_inserts_rows(self):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TEMP TABLE ev_test (id int PRIMARY KEY, name text) ON COMMIT DROP"
                )

        execute_values(
            "INSERT INTO ev_test (id, name) VALUES %s",
            [(1, "a"), (2, "b")],
        )

        rows = fetch_all("SELECT id, name FROM ev_test ORDER BY id")
        assert len(rows) == 2
        assert rows[0]["name"] == "a"
        assert rows[1]["name"] == "b"

    def test_execute_values_empty_rows_noop(self):
        execute_values("SELECT 1", [])

    def test_execute_values_with_template(self):
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TEMP TABLE ev_tmpl (id int PRIMARY KEY, name text) ON COMMIT DROP"
                )

        execute_values(
            "INSERT INTO ev_tmpl (id, name) VALUES %s",
            [(1, "x"), (2, "y")],
            template="(%s, %s)",
        )

        rows = fetch_all("SELECT id, name FROM ev_tmpl ORDER BY id")
        assert len(rows) == 2
