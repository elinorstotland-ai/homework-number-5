"""Opt-in tests against an explicitly configured, disposable empty Postgres DB.

They never use SUPABASE_URL and refuse nonempty test databases before setup.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import uuid

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))


def _connect():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to an empty, disposable test database")
    return psycopg.connect(url)


@pytest.fixture(scope="session", autouse=True)
def empty_stage1_database():
    conn = _connect()
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("""
                SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE c.relkind IN ('r','p','v','m','S')
                  AND n.nspname NOT IN ('pg_catalog','information_schema','pg_toast')
            """)
            count = cur.fetchone()[0]
            if count:
                pytest.fail("TEST_DATABASE_URL is not empty; refusing to modify it")
            cur.execute("""
                DO $$ BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF;
                  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
                  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF;
                  ALTER ROLE service_role BYPASSRLS;
                END $$
            """)
            for migration in MIGRATIONS:
                cur.execute(migration.read_text(encoding="utf-8"), prepare=False)
    finally:
        conn.close()
    yield


def _as_service_role(cur):
    cur.execute("SET ROLE service_role")


def _create(cur, supplier, lines, key, scenario="budget"):
    import json
    cur.execute("SELECT public.create_inventory_draft(%s,%s,%s::jsonb,%s)",
                (scenario, supplier, json.dumps(lines), key))
    row = cur.fetchone()
    return row[0] if not isinstance(row, dict) else next(iter(row.values()))


def _expect_rejected(cur, supplier, lines, key):
    cur.execute("SAVEPOINT invalid_order")
    try:
        _create(cur, supplier, lines, key)
    except psycopg.Error:
        cur.execute("ROLLBACK TO SAVEPOINT invalid_order")
    else:
        cur.execute("ROLLBACK TO SAVEPOINT invalid_order")
        pytest.fail("invalid draft unexpectedly succeeded")
    finally:
        cur.execute("RELEASE SAVEPOINT invalid_order")


def test_rpc_validation_idempotency_and_rollback(empty_stage1_database):
    conn = _connect()
    try:
        conn.execute("BEGIN")
        with conn.cursor() as cur:
            _as_service_role(cur)
            cur.execute("SELECT public.reset_inventory_demo('budget')")
            key = "stage2-it-" + str(uuid.uuid4())
            first = _create(cur, "TECH", [{"sku": "CHAIR-ERG", "quantity": 50}], key)
            replay = _create(cur, "TECH", [{"sku": "CHAIR-ERG", "quantity": 50}], key)
            assert first["order_id"] == replay["order_id"] and replay["reused"] is True
            _expect_rejected(cur, "TECH", [{"sku": "CHAIR-ERG", "quantity": 51}], key)
            _expect_rejected(cur, "TECH", [{"sku": "TONER-BLK", "quantity": 100}], "budget-overrun")
            _expect_rejected(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 10.5}], "bad-fraction")
            _expect_rejected(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 15}], "bad-pack")
            _expect_rejected(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 9}], "bad-moq")
            _create(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 700}], "cap-first")
            _expect_rejected(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 700}], "cap-second")
            cur.execute("SELECT public.reset_inventory_demo('budget')")
            _expect_rejected(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 10000}], "cap-10000")
            cur.execute("SELECT public.reset_inventory_demo('budget')")
            _create(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 700}], "cross-supplier-cap-first")
            _expect_rejected(cur, "WEST", [{"sku": "PAPER-A4", "quantity": 700}], "cross-supplier-cap-second")
            conn.rollback()
    finally:
        conn.close()


def test_concurrent_drafts_cannot_exceed_shared_budget(empty_stage1_database):
    admin = _connect()
    try:
        admin.execute("SELECT public.reset_inventory_demo('budget')")
        admin.commit()
    finally:
        admin.close()
    prefix = "stage2-concurrent-" + str(uuid.uuid4())

    def attempt(sku, quantity, supplier, suffix):
        conn = _connect()
        try:
            with conn.cursor() as cur:
                _as_service_role(cur)
                result = _create(cur, supplier, [{"sku": sku, "quantity": quantity}], prefix + suffix)
            conn.commit()
            return (True, result.get("total"))
        except psycopg.Error:
            conn.rollback()
            return (False, None)
        finally:
            conn.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda x: attempt(*x), [
                ("TONER-BLK", 100, "TECH", "-toner"), ("CHAIR-ERG", 50, "TECH", "-chair")
            ]))
        assert sum(1 for ok, _ in results if ok) == 1
        cleanup = _connect()
        try:
            cleanup.execute("DELETE FROM inventory.purchase_orders WHERE idempotency_key LIKE %s", (prefix + "%",))
            cleanup.commit()
        finally:
            cleanup.close()
    finally:
        reset = _connect()
        try:
            reset.execute("SELECT public.reset_inventory_demo('disruption')")
            reset.commit()
        finally:
            reset.close()


def test_draft_send_receive_transitions_and_replays_are_repeat_safe(empty_stage1_database):
    from psycopg.rows import dict_row

    conn = _connect()
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            _as_service_role(cur)
            cur.execute("SELECT public.reset_inventory_demo('disruption')")
            cur.execute("SELECT * FROM public.list_inventory() WHERE sku='PAPER-A4'")
            before = cur.fetchone()
            assert before["on_hand"] == 160 and before["on_order"] == 0

            draft = _create(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 20}], "lifecycle:North", scenario="disruption")
            assert draft["status"] == "draft" and draft["reused"] is False
            replay = _create(cur, "NORTH", [{"sku": "PAPER-A4", "quantity": 20}], "lifecycle:North", scenario="disruption")
            assert replay["order_id"] == draft["order_id"] and replay["reused"] is True
            cur.execute("SELECT * FROM public.list_inventory() WHERE sku='PAPER-A4'")
            after_draft = cur.fetchone()
            assert after_draft["on_hand"] == 160 and after_draft["on_order"] == 0

            cur.execute("SELECT public.send_inventory_order(%s::uuid)", (draft["order_id"],))
            first_send = next(iter(cur.fetchone().values()))
            cur.execute("SELECT public.send_inventory_order(%s::uuid)", (draft["order_id"],))
            replay_send = next(iter(cur.fetchone().values()))
            assert first_send["status"] == replay_send["status"] == "sent"
            cur.execute("SELECT * FROM public.list_inventory() WHERE sku='PAPER-A4'")
            after_send = cur.fetchone()
            assert after_send["on_hand"] == 160 and after_send["on_order"] == 20

            cur.execute("SELECT public.advance_inventory_clock(2)")
            assert next(iter(cur.fetchone().values())).isoformat() == "2026-03-03"
            cur.execute("SELECT public.receive_due_inventory_orders()")
            assert next(iter(cur.fetchone().values())) == 1
            cur.execute("SELECT public.receive_due_inventory_orders()")
            assert next(iter(cur.fetchone().values())) == 0
            cur.execute("SELECT * FROM public.list_inventory() WHERE sku='PAPER-A4'")
            after_receipt = cur.fetchone()
            assert after_receipt["on_hand"] == 180 and after_receipt["on_order"] == 0
        conn.rollback()  # preserve the freshly migrated disposable DB fixtures
    finally:
        conn.close()


def test_same_thread_restores_messages_after_new_runtime(empty_stage1_database):
    from langchain_core.messages import AIMessage

    from inventory_agent.checkpointing import open_checkpoint_store
    from inventory_agent.graph import create_agent
    from inventory_agent.service import InventoryService

    class Response:
        def __init__(self, data): self.data = data
        def execute(self): return self

    class ReadOnlyClient:
        def rpc(self, name, args):
            if name != "list_inventory":
                raise AssertionError("Checkpoint smoke test must remain read-only")
            return Response([])

    class ToolCallingModel:
        def bind_tools(self, tools): return self
        def invoke(self, messages):
            if "startup validation" in str(messages[-1].content).lower():
                return AIMessage(content="", tool_calls=[{
                    "name": "list_inventory", "args": {}, "id": "checkpoint-probe", "type": "tool_call"
                }])
            return AIMessage(content="Saved conversation continued.")

    database_url = os.environ["TEST_DATABASE_URL"]
    thread_id = "stage2-restart-" + str(uuid.uuid4())
    service = InventoryService(ReadOnlyClient())
    conn1, saver1 = open_checkpoint_store(database_url, require_supabase_pooler=False)
    agent1 = create_agent(service, ToolCallingModel(), saver1, close_callback=conn1.close)
    try:
        agent1.run("message before restart", thread_id)
    finally:
        agent1.close()

    conn2, saver2 = open_checkpoint_store(database_url, require_supabase_pooler=False)
    agent2 = create_agent(service, ToolCallingModel(), saver2, close_callback=conn2.close)
    try:
        result = agent2.run("message after restart", thread_id)
        all_text = " ".join(str(message.content) for message in result["messages"])
        assert "message before restart" in all_text
        assert "message after restart" in all_text
    finally:
        agent2.close()
        cleanup_conn, cleanup_saver = open_checkpoint_store(database_url, require_supabase_pooler=False)
        try:
            cleanup_saver.delete_thread(thread_id)
        finally:
            cleanup_conn.close()
