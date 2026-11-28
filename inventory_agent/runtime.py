"""Environment-based startup for a prevalidated inventory agent."""

import os

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from .checkpointing import open_checkpoint_store
from .graph import create_agent, openai_model_from_env
from .service import InventoryService, get_service_from_env


def create_runtime(service: InventoryService | None = None, model=None):
    """Open Stage 1 services, validate before returning a runnable agent."""
    active_service = service or get_service_from_env()
    active_model = model or openai_model_from_env()
    conn, checkpointer = open_checkpoint_store()
    try:
        return create_agent(active_service, active_model, checkpointer, close_callback=conn.close)
    except Exception:
        conn.close()
        raise
