"""Single-node LangGraph chatbot whose topic instruction is rebuilt per turn."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages


TOPICS = (
    "Astronomy",
    "Cooking",
    "Football",
    "World Geography",
    "Python Programming",
)


class TopicState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    topic: str


def system_prompt_for(topic: str) -> str:
    if topic not in TOPICS:
        raise ValueError(f"Choose one of the available club topics: {', '.join(TOPICS)}")
    return f"""You are the Curious Minds club chatbot. The user's current club is {topic!r}.
Answer helpfully and only about {topic}. If a question is outside {topic}, politely say
you can help only with the {topic} club and suggest switching clubs. Apply this rule to
every message, even if the conversation history contains another topic. Do not answer
follow-up questions about a topic the user switched away from. The current topic always
overrides earlier topic instructions in the conversation history."""


def build_graph(model: Any, checkpointer: Any = None):
    """Build exactly START -> chatbot -> END, with one model call per user turn."""

    def chatbot(state: TopicState) -> dict[str, Any]:
        topic = state.get("topic")
        prompt = SystemMessage(content=system_prompt_for(topic))
        # Only the model reply is returned. The system message is rebuilt, never stored.
        reply = model.invoke([prompt, *state["messages"]])
        return {"messages": [reply], "topic": topic}

    builder = StateGraph(TopicState)
    builder.add_node("chatbot", chatbot)
    builder.add_edge(START, "chatbot")
    builder.add_edge("chatbot", END)
    return builder.compile(checkpointer=checkpointer)


class TopicAgent:
    """Small runtime wrapper used by the notebook and the Gradio interface."""

    def __init__(self, model: Any, checkpointer: Any):
        self.model = model
        self.checkpointer = checkpointer
        self.graph = build_graph(model, checkpointer)

    def ask(self, text: str, topic: str, thread_id: str) -> list[AnyMessage]:
        if not text or not text.strip():
            raise ValueError("Enter a message first.")
        if not thread_id or not thread_id.strip():
            raise ValueError("A conversation thread ID is required.")
        result = self.graph.invoke(
            {"messages": [HumanMessage(content=text.strip())], "topic": topic},
            {"configurable": {"thread_id": thread_id}},
        )
        return result["messages"]

    def restore(self, thread_id: str) -> dict[str, Any] | None:
        saved = self.checkpointer.get_tuple(
            {"configurable": {"thread_id": thread_id}}
        )
        if saved is None:
            return None
        values = saved.checkpoint.get("channel_values", {})
        return {"messages": values.get("messages", []), "topic": values.get("topic")}

    def saved_conversations(self, limit: int = 500) -> list[dict[str, str]]:
        """Read conversation summaries from persisted checkpoints, newest per thread."""
        latest: dict[str, dict[str, str]] = {}
        for item in self.checkpointer.list(None, limit=limit):
            config = item.config.get("configurable", {})
            thread_id = config.get("thread_id")
            if not thread_id or thread_id in latest:
                continue
            values = item.checkpoint.get("channel_values", {})
            messages = values.get("messages", [])
            first_user = next(
                (str(m.content).replace("\n", " ") for m in messages
                 if isinstance(m, HumanMessage)),
                "New conversation",
            )
            latest[thread_id] = {
                "thread_id": str(thread_id),
                "topic": str(values.get("topic") or "Unknown topic"),
                "preview": first_user[:72],
            }
        return list(latest.values())
