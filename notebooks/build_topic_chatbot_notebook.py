"""Generate the self-contained Curious Minds Colab notebook from topic_chatbot sources."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "topic_chatbot"
OUTPUT = ROOT / "notebooks" / "topic_chatbot_colab.ipynb"


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(keepends=True)}


def code(text: str, tag: str | None = None) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {"tags": [tag]} if tag else {},
        "outputs": [],
        "source": text.splitlines(keepends=True),
    }


def read_source(name: str, replacements: tuple[tuple[str, str], ...] = ()) -> str:
    text = (SOURCE / name).read_text(encoding="utf-8")
    for old, new in replacements:
        if old not in text:
            raise ValueError(f"Could not adapt {name}: expected source fragment missing: {old!r}")
        text = text.replace(old, new)
    return text


def build() -> dict:
    lock = (SOURCE / "requirements.lock.txt").read_text(encoding="utf-8")
    graph_source = read_source("graph.py")
    persistence_source = read_source("persistence.py")
    ui_source = read_source(
        "ui.py",
        (("from .graph import TOPICS, TopicAgent", "# TOPICS and TopicAgent are defined in the graph cell."),),
    )

    install = f'''# This notebook targets Python 3.12 and installs the checked-in exact direct pins.
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.version_info[:2] != (3, 12):
    raise RuntimeError("Select a Python 3.12 Colab runtime, then rerun this cell.")
_requirements = {lock!r}
with tempfile.NamedTemporaryFile("w", suffix="-topic-chatbot-requirements.txt", delete=False, encoding="utf-8") as _f:
    _f.write(_requirements)
    _requirements_path = Path(_f.name)
try:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(_requirements_path)], check=True)
finally:
    _requirements_path.unlink(missing_ok=True)
print("Pinned topic-chatbot dependencies installed.")
'''
    secrets = '''# Read credentials from Colab Secrets. Values are never displayed or saved in this notebook.
import os
import sys
from google.colab import userdata

if sys.version_info[:2] != (3, 12):
    raise RuntimeError("Select Python 3.12 before continuing.")
_required_secret_names = ("OPENAI_API_KEY", "OPENAI_MODEL", "SUPABASE_DB_URL")
_missing = []
for _name in _required_secret_names:
    _value = userdata.get(_name)
    if not _value:
        _missing.append(_name)
    else:
        os.environ[_name] = _value
del _name, _value
if _missing:
    raise RuntimeError("Add these names in Colab Secrets, enable notebook access, and rerun: " + ", ".join(_missing))
print("Required secrets loaded; values are hidden.")
'''
    live_model = '''# Set OPENAI_MODEL to a model available to your account. This check makes one short API call.
import os
from langchain.chat_models import init_chat_model

if not os.environ.get("OPENAI_MODEL"):
    raise RuntimeError("Set OPENAI_MODEL in Colab Secrets.")
try:
    model = init_chat_model(os.environ["OPENAI_MODEL"], timeout=30, max_retries=2)
    _check = model.invoke("Reply with exactly: ready")
except Exception as exc:
    raise RuntimeError(f"Model access check failed ({type(exc).__name__}). Check OPENAI_MODEL and Colab Secrets.") from None
if not getattr(_check, "content", None):
    raise RuntimeError("Model access check returned no text; stop before running the app.")
del _check
print("Model access passed. The selected model is available; no model name or secret was printed.")
'''
    connection = '''# The migration must already exist in the selected project. This runs PostgresSaver.setup()
# only in topic_chatbot_checkpoints, then verifies the tables and builds the graph.
from topic_chatbot.graph import TopicAgent  # replaced below by inline definitions
'''
    # The notebook source cell is self-contained: replace package-local module imports with inline names.
    connection = '''from langchain.chat_models import init_chat_model

model = init_chat_model(os.environ["OPENAI_MODEL"], timeout=30, max_retries=2)
runtime = open_checkpoint_runtime()
agent = TopicAgent(model, runtime.saver)
checkpoint_tables = runtime.connection.execute(
    "SELECT table_name FROM information_schema.tables "
    "WHERE table_schema = 'topic_chatbot_checkpoints' ORDER BY table_name"
).fetchall()
print("Checkpoint tables created in the private schema:", [row["table_name"] for row in checkpoint_tables])
'''
    scripted = '''# Offline graph smoke test: no model API and no database writes.
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver

class ScriptedModel:
    def __init__(self):
        self.calls = []
    def invoke(self, messages):
        self.calls.append(messages)
        return AIMessage(content=f"scripted reply {len(self.calls)}")

_fake = ScriptedModel()
_memory_agent = TopicAgent(_fake, InMemorySaver())
_memory_agent.ask("How do I make pancakes?", "Cooking", "offline-demo")
_memory_agent.ask("Who won the 2022 World Cup?", "Football", "offline-demo")
assert len(_fake.calls) == 2
assert all(isinstance(call[0], SystemMessage) for call in _fake.calls)
assert "only about Cooking" in _fake.calls[0][0].content
assert "only about Football" in _fake.calls[1][0].content
assert all(not isinstance(message, SystemMessage) for message in _memory_agent.restore("offline-demo")["messages"])
assert _memory_agent.restore("offline-demo")["topic"] == "Football"
assert set(_memory_agent.graph.get_graph().nodes) == {"__start__", "chatbot", "__end__"}
print("Offline graph checks passed: one node, one call per turn, fresh topic prompt, no stored system message.")
'''
    live_examples = '''# Live standalone graph exercise. Four short calls; these use your selected model.
import uuid
THREAD_ID = "class-demo-" + str(uuid.uuid4())
demo_thread = THREAD_ID
print("Thread ID:", THREAD_ID)  # Keep this non-secret ID to restore after a runtime restart.
agent.ask("How do I make pancakes?", "Cooking", THREAD_ID)
agent.ask("Who won the 2022 World Cup?", "Cooking", THREAD_ID)  # should refuse and suggest Football
agent.ask("Who won the 2022 World Cup?", "Football", THREAD_ID)  # should answer
agent.ask("And how long do I fry each pancake?", "Football", THREAD_ID)  # should refuse old topic
state = agent.restore(THREAD_ID)
assert state["topic"] == "Football"
print("Current topic:", state["topic"], "| saved messages:", len(state["messages"]))
'''
    restore = '''# AFTER restarting the Colab runtime: run setup, secrets, and source cells again, then set the old ID below.
# The saved conversation list comes from PostgresSaver; selecting an ID restores messages AND topic.
THREAD_ID_TO_RESTORE = ""  # Paste the non-secret ID printed by your earlier run.
if THREAD_ID_TO_RESTORE.strip():
    saved_state = agent.restore(THREAD_ID_TO_RESTORE.strip())
    if saved_state is None:
        raise RuntimeError("No saved conversation found for that ID.")
    restored_topic = saved_state["topic"]
    restored_messages = saved_state["messages"]
    print("Restored topic:", restored_topic, "| messages:", len(restored_messages))
    print("Saved conversations:", agent.saved_conversations())
else:
    print("Set THREAD_ID_TO_RESTORE to test restoration after a runtime restart.")
'''
    launch = '''# Public Gradio share links let anyone with the link spend your OpenAI API key.
# Do not post or share the link. Stop this cell as soon as your class demo is finished.
demo = build_ui(agent)
demo.launch(share=True)
'''
    close = '''# Run after stopping the Gradio server. The session-pooler connection stays open for the whole app session.
runtime.close()
print("Postgres connection closed.")
'''

    cells = [
        md("""# Curious Minds Club Chatbot: Memory That Survives a Restart

Topic-locked LangGraph chatbot with a Supabase PostgreSQL checkpointer and a Gradio interface. The full application code is embedded below; no repository upload or local-module import is needed.

**Before running:** use the selected project only, apply the saved `topic_chatbot_checkpoints` migration, add `OPENAI_API_KEY`, `OPENAI_MODEL`, and `SUPABASE_DB_URL` to Colab Secrets, and enable notebook access. The Supabase URL must be the session-pooler URI on port 5432 with SSL. Never paste keys or URIs into cells or share output containing them."""),
        code(install, "setup"),
        code(secrets, "secrets"),
        md("## Inline graph source (from `topic_chatbot/graph.py`)"),
        code(graph_source, "inline-graph"),
        md("## Inline persistence source (from `topic_chatbot/persistence.py`)"),
        code(persistence_source, "inline-persistence"),
        md("## Inline Gradio source (from `topic_chatbot/ui.py`)"),
        code(ui_source, "inline-ui"),
        md("## Validate model access before running live examples"),
        code(live_model, "model-check"),
        md("## Connect PostgresSaver and inspect its tables"),
        code(connection, "database-connect"),
        md("## Draw and inspect the one-node graph"),
        code("from IPython.display import Image, display\ndisplay(Image(agent.graph.get_graph().draw_mermaid_png()))\nprint(agent.graph.get_graph().draw_mermaid())", "graph-drawing"),
        md("## Run offline graph checks"),
        code(scripted, "offline-test"),
        md("## Run the graph by itself before opening Gradio"),
        code(live_examples, "live-graph-example"),
        md("## Run the Gradio interface"),
        code(launch, "gradio-launch"),
        md("## Restore after a runtime restart"),
        code(restore, "restore"),
        md("## Close the database connection"),
        code(close, "close"),
        md("""## What to do after the demo

- Restart the runtime and restore the same `THREAD_ID`; confirm that both messages and the selected topic return.
- Try unrelated questions and a follow-up to a club you switched away from. The prompt is a guard, not a proof of perfect topic enforcement.
- In Supabase Table Editor, inspect only the `topic_chatbot_checkpoints` tables. `checkpoint_migrations` tracks the checkpointer DDL version; the other tables hold serialized graph state, messages, and pending writes.
- Submit this project's GitHub link, the notebook's Colab link, and a truthful 4–6 sentence reflection after you have observed a live run. Do not invent test results."""),
    ]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"name": OUTPUT.name, "provenance": []},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def main() -> None:
    notebook = build()
    OUTPUT.write_text(json.dumps(notebook, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Built {OUTPUT.relative_to(ROOT)} with {len(notebook['cells'])} cells and cleared outputs.")


if __name__ == "__main__":
    main()
