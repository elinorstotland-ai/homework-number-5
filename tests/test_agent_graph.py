from __future__ import annotations

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("langchain_core")

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from inventory_agent.graph import MODEL_TOOL_NAMES, ModelValidationError, create_agent
from inventory_agent.service import InventoryService


class Response:
    def __init__(self, data):
        self.data = data

    def execute(self):
        return self


class ReadOnlyRpcClient:
    def __init__(self):
        self.calls = []

    def rpc(self, name, args):
        self.calls.append(name)
        if name == "list_inventory":
            return Response([])
        raise AssertionError(f"Unexpected RPC during graph test: {name}")


class StartupValidatedModel:
    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        last = messages[-1]
        if "startup validation" in str(last.content).lower():
            return AIMessage(content="", tool_calls=[{
                "name": "list_inventory", "args": {}, "id": "startup-check", "type": "tool_call"
            }])
        return AIMessage(content="Conversation continued.")


class ModelWithoutToolCall:
    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        return AIMessage(content="I cannot call a tool.")


def test_tool_access_is_validated_before_graph_and_thread_resumes():
    client = ReadOnlyRpcClient()
    service = InventoryService(client)
    checkpointer = InMemorySaver()
    first = create_agent(service, StartupValidatedModel(), checkpointer)
    assert first.validation["tool_count"] == 13
    assert tuple(tool.name for tool in first.tools) == MODEL_TOOL_NAMES
    assert client.calls == ["list_inventory"]  # startup probe is read-only

    seen = {}
    original_invoke = first.graph.invoke

    def record_config(*args, **kwargs):
        seen.update(kwargs.get("config", {}))
        return original_invoke(*args, **kwargs)

    first.graph.invoke = record_config
    first.run("first message", "same-thread")
    assert seen["recursion_limit"] == 30

    # A fresh graph/runtime, same saver and thread ID, resumes prior state.
    second = create_agent(service, StartupValidatedModel(), checkpointer)
    result = second.run("second message", "same-thread")
    text = " ".join(str(message.content) for message in result["messages"])
    assert "first message" in text and "second message" in text


def test_startup_rejects_model_without_tool_call_before_running_tool():
    client = ReadOnlyRpcClient()
    with pytest.raises(ModelValidationError):
        create_agent(InventoryService(client), ModelWithoutToolCall(), InMemorySaver())
    assert client.calls == []
