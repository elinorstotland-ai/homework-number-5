"""Connect the LangGraph PostgresSaver to an isolated Supabase schema."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer


@dataclass
class CheckpointRuntime:
    connection: psycopg.Connection
    saver: PostgresSaver

    def close(self) -> None:
        self.connection.close()


def open_checkpoint_runtime(database_url: str | None = None) -> CheckpointRuntime:
    uri = database_url or os.environ.get("SUPABASE_DB_URL")
    if not uri:
        raise RuntimeError("Set SUPABASE_DB_URL in Colab Secrets before connecting.")
    parsed = urlsplit(uri)
    if parsed.port != 5432 or not (parsed.hostname or "").endswith(".pooler.supabase.com"):
        raise ValueError("Use the Supabase session-pooler URI on port 5432.")
    if "require" not in parse_qs(parsed.query).get("sslmode", []):
        raise ValueError("The Supabase database URI must require SSL (sslmode=require).")
    connection = psycopg.connect(
        uri,
        autocommit=True,
        row_factory=dict_row,
        prepare_threshold=0,
        options="-c search_path=topic_chatbot_checkpoints",
    )
    try:
        saver = PostgresSaver(
            connection,
            serde=JsonPlusSerializer(allowed_msgpack_modules=None),
        )
        # The package's pinned DDL is created only in our dedicated private schema.
        saver.setup()
        return CheckpointRuntime(connection, saver)
    except Exception:
        connection.close()
        raise
