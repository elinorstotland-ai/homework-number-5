"""Gradio Blocks interface; thread IDs and messages come from PostgresSaver."""

from __future__ import annotations

import uuid
from typing import Any

import gradio as gr
from langchain_core.messages import AIMessage, HumanMessage

from .graph import TOPICS, TopicAgent


def _history(messages: list[Any]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for message in messages:
        if isinstance(message, HumanMessage):
            rows.append({"role": "user", "content": str(message.content)})
        elif isinstance(message, AIMessage):
            rows.append({"role": "assistant", "content": str(message.content)})
    return rows


def build_ui(agent: TopicAgent) -> gr.Blocks:
    with gr.Blocks(title="Curious Minds Club Chatbot") as demo:
        gr.Markdown("# Curious Minds Club Chatbot\nChoose a club topic; change it any time.")
        thread_id = gr.State(lambda: str(uuid.uuid4()))
        with gr.Row():
            topic = gr.Dropdown(choices=list(TOPICS), value=TOPICS[0], label="Club topic")
            conversations = gr.Dropdown(choices=[], value=None, label="Saved conversations")
            refresh_button = gr.Button("Refresh conversations")
            new_button = gr.Button("New conversation")
        chat = gr.Chatbot(label="Conversation", height=440)
        message = gr.Textbox(label="Message", placeholder="Ask about this club…", lines=2)

        def choices():
            saved = agent.saved_conversations()
            return gr.Dropdown(
                choices=[
                    (f"{item['topic']} — {item['preview']} [{item['thread_id'][:8]}]",
                     item["thread_id"])
                    for item in saved
                ],
                value=None,
            )

        def new_conversation():
            return str(uuid.uuid4()), [], None

        def restore_conversation(selected_id: str | None):
            if not selected_id:
                return [], TOPICS[0], str(uuid.uuid4())
            saved = agent.restore(selected_id)
            if not saved:
                return [], TOPICS[0], str(uuid.uuid4())
            selected_topic = saved["topic"]
            if selected_topic not in TOPICS:
                selected_topic = TOPICS[0]
            return _history(saved["messages"]), selected_topic, selected_id

        def submit(text: str, selected_topic: str, active_id: str, visible_history):
            messages = agent.ask(text, selected_topic, active_id)
            return "", _history(messages), choices()

        refresh_button.click(choices, outputs=conversations)
        new_button.click(new_conversation, outputs=[thread_id, chat, conversations])
        conversations.input(
            restore_conversation,
            inputs=conversations,
            outputs=[chat, topic, thread_id],
        )
        message.submit(
            submit,
            inputs=[message, topic, thread_id, chat],
            outputs=[message, chat, conversations],
        )
        demo.load(choices, outputs=conversations)
    return demo
