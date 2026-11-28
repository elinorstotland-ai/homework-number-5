"""Connect PostgresSaver to the frozen Stage 1 checkpoint schema."""

import os

# Must be set before importing LangGraph's serializer modules.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


def open_checkpoint_store(
    database_url: str | None = None, *, require_supabase_pooler: bool = True
) -> tuple[Any, Any]:
    """Return (connection, saver), verifying existing v3.2.1 DDL without setup()."""
    db_url = database_url or _get_db_url()
    if require_supabase_pooler:
        _validate_session_pooler_uri(db_url)
    try:
        import psycopg
        from psycopg.rows import dict_row
        from langgraph.checkpoint.postgres import PostgresSaver
        from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    except ImportError as exc:
        raise RuntimeError(f"Checkpoint dependencies are unavailable ({type(exc).__name__}).") from None

    conn = None
    try:
        conn = psycopg.connect(
            _connection_uri_with_timeout(db_url),
            autocommit=True,
            row_factory=dict_row,
            options="-c search_path=inventory_checkpoints -c statement_timeout=15000 -c lock_timeout=5000",
        )
        with conn.cursor() as cur:
            cur.execute("SELECT current_schema() AS schema_name")
            if cur.fetchone()["schema_name"] != "inventory_checkpoints":
                raise RuntimeError("Database search path did not resolve to the Stage 1 checkpoint schema.")
            cur.execute("SELECT v FROM checkpoint_migrations ORDER BY v")
            versions = [row["v"] for row in cur.fetchall()]
            if versions != list(range(9)):
                raise RuntimeError("Frozen checkpoint DDL version check failed; expected migration versions 0 through 8.")
            cur.execute("""
                SELECT count(*) AS table_count FROM information_schema.tables
                WHERE table_schema=current_schema() AND table_name IN
                  ('checkpoint_migrations','checkpoints','checkpoint_blobs','checkpoint_writes')
            """)
            if cur.fetchone()["table_count"] != 4:
                raise RuntimeError("One or more frozen checkpoint tables are missing.")
            cur.execute("""
                WITH required_tables(table_name) AS (
                  VALUES ('checkpoint_migrations'), ('checkpoints'),
                         ('checkpoint_blobs'), ('checkpoint_writes')
                ), required_privileges(privilege) AS (
                  VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE')
                )
                SELECT bool_and(has_table_privilege(
                    current_user,
                    format('%I.%I', current_schema(), t.table_name)::regclass,
                    p.privilege
                )) AS has_all
                FROM required_tables t CROSS JOIN required_privileges p
            """)
            if not cur.fetchone()["has_all"]:
                raise RuntimeError("Checkpoint database role lacks required table privileges.")
        saver = PostgresSaver(conn, serde=JsonPlusSerializer(allowed_msgpack_modules=None))
        return conn, saver
    except Exception as exc:
        if conn is not None:
            conn.close()
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(f"Checkpoint connection or frozen-DDL check failed ({type(exc).__name__}); details are hidden.") from None


def _get_db_url() -> str:
    url = os.environ.get("SUPABASE_DB_URI")
    if url:
        return url
    try:
        from google.colab import userdata  # type: ignore[import-not-found]
        url = userdata.get("SUPABASE_DB_URI")
    except Exception:
        url = None
    if not url:
        raise RuntimeError("Set SUPABASE_DB_URI in Colab Secrets; its value is never displayed.")
    return url


def _validate_session_pooler_uri(db_url: str) -> None:
    parsed = urlparse(db_url)
    params = parse_qs(parsed.query)
    sslmode = (params.get("sslmode") or [""])[0].lower()
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError("SUPABASE_DB_URI must be a PostgreSQL session-pooler URI.")
    if parsed.port != 5432 or not (parsed.hostname or "").endswith(".pooler.supabase.com"):
        raise RuntimeError("Use the Supabase session pooler host on port 5432 for Colab.")
    if sslmode not in {"require", "verify-ca", "verify-full"}:
        raise RuntimeError("SUPABASE_DB_URI must require SSL (sslmode=require or stronger).")


def _connection_uri_with_timeout(db_url: str) -> str:
    parsed = urlparse(db_url)
    params = parse_qs(parsed.query)
    params.setdefault("connect_timeout", ["10"])
    query = urlencode(params, doseq=True)
    return urlunparse(parsed._replace(query=query))
