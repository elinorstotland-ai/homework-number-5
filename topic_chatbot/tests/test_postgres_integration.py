from __future__ import annotations

import os
import uuid

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row
from langchain_core.messages import AIMessage
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from topic_chatbot.graph import TopicAgent


class ScriptedModel:
    def invoke(self, messages):
        return AIMessage(content="The saved club conversation continued.")


@pytest.mark.integration
def test_checkpoint_restore_and_conversation_listing_after_reconnect():
    uri = os.environ.get("TEST_DATABASE_URL")
    if not uri:
        pytest.skip("Set TEST_DATABASE_URL to an empty, disposable database")
    if uri == os.environ.get("SUPABASE_DB_URL"):
        pytest.fail("TEST_DATABASE_URL must never point to the selected Supabase project")

    conn1 = conn2 = None
    schema = "topic_chatbot_test_" + uuid.uuid4().hex[:12]
    setup = psycopg.connect(uri, autocommit=True, row_factory=dict_row)
    try:
        tables = setup.execute(
            """SELECT count(*) AS n FROM pg_class c
               JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE c.relkind IN ('r','p','v','m','f')
                 AND n.nspname NOT IN ('pg_catalog','information_schema')
                 AND n.nspname NOT LIKE 'pg_toast%'"""
        ).fetchone()["n"]
        if tables:
            pytest.fail("TEST_DATABASE_URL must point to an empty disposable database")
        setup.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

        conn1 = psycopg.connect(uri, autocommit=True, row_factory=dict_row,
                                prepare_threshold=0)
        conn1.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        saver1 = PostgresSaver(conn1, serde=JsonPlusSerializer(allowed_msgpack_modules=None))
        saver1.setup()
        agent1 = TopicAgent(ScriptedModel(), saver1)
        thread_id = "reconnect-" + uuid.uuid4().hex
        agent1.ask("Tell me about Mars.", "Astronomy", thread_id)

        conn2 = psycopg.connect(uri, autocommit=True, row_factory=dict_row,
                                prepare_threshold=0)
        conn2.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        saver2 = PostgresSaver(conn2, serde=JsonPlusSerializer(allowed_msgpack_modules=None))
        agent2 = TopicAgent(ScriptedModel(), saver2)
        restored = agent2.restore(thread_id)
        assert restored is not None
        assert restored["topic"] == "Astronomy"
        assert [m.type for m in restored["messages"]] == ["human", "ai"]
        assert any(row["thread_id"] == thread_id for row in agent2.saved_conversations())
    finally:
        if conn2 is not None:
            conn2.close()
        if conn1 is not None:
            conn1.close()
        setup.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        setup.close()
