from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver

from topic_chatbot.graph import TOPICS, TopicAgent, build_graph
from topic_chatbot.persistence import open_checkpoint_runtime


class ScriptedModel:
    def __init__(self) -> None:
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return AIMessage(content=f"scripted reply {len(self.calls)}")


def test_one_node_one_model_call_fresh_prompt_and_thread_state():
    model = ScriptedModel()
    saver = InMemorySaver()
    graph = build_graph(model, saver)
    assert set(graph.get_graph().nodes) == {"__start__", "chatbot", "__end__"}
    agent = TopicAgent(model, saver)

    first = agent.ask("How do I make pancakes?", "Cooking", "club-thread-1")
    second = agent.ask("Who won the 2022 World Cup?", "Football", "club-thread-1")

    assert len(model.calls) == 2
    assert all(isinstance(call[0], SystemMessage) for call in model.calls)
    assert "only about Cooking" in model.calls[0][0].content
    assert "only about Football" in model.calls[1][0].content
    assert [m.type for m in model.calls[1][1:]] == ["human", "ai", "human"]
    assert all(not isinstance(message, SystemMessage) for message in second)
    assert len(first) == 2
    restored = agent.restore("club-thread-1")
    assert restored is not None
    assert restored["topic"] == "Football"
    assert [m.type for m in restored["messages"]] == ["human", "ai", "human", "ai"]
    saved = agent.saved_conversations()
    assert saved[0]["thread_id"] == "club-thread-1"
    assert saved[0]["topic"] == "Football"
    assert saved[0]["preview"] == "How do I make pancakes?"


def test_invalid_topic_fails_before_model_call():
    model = ScriptedModel()
    agent = TopicAgent(model, InMemorySaver())
    try:
        agent.ask("Hello", "Video Games", "bad-topic")
    except ValueError as exc:
        assert "Choose one of the available club topics" in str(exc)
    else:
        raise AssertionError("invalid topic was accepted")
    assert not model.calls


def test_topics_are_the_five_clubs_from_the_assignment():
    assert TOPICS == (
        "Astronomy", "Cooking", "Football", "World Geography", "Python Programming"
    )


def test_checkpoint_connection_requires_supabase_session_pooler_ssl_uri():
    for uri in (
        "postgresql://postgres:password@db.example.supabase.co:5432/postgres?sslmode=require",
        "postgresql://postgres:password@aws-0-eu-central-1.pooler.supabase.com:6543/postgres?sslmode=require",
        "postgresql://postgres:password@aws-0-eu-central-1.pooler.supabase.com:5432/postgres",
    ):
        try:
            open_checkpoint_runtime(uri)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe or incorrect database URL was accepted")
