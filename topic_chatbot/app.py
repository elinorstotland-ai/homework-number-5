"""Local entry point. Colab has an equivalent self-contained notebook cell."""

from __future__ import annotations

import os

from langchain.chat_models import init_chat_model

from .graph import TopicAgent
from .persistence import open_checkpoint_runtime
from .ui import build_ui


def main() -> None:
    model_name = os.environ.get("OPENAI_MODEL")
    if not model_name:
        raise RuntimeError("Set OPENAI_MODEL to a chat model available to your account.")
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY in your environment or Colab Secrets.")
    model = init_chat_model(model_name, timeout=30, max_retries=2)
    runtime = open_checkpoint_runtime()
    try:
        # Small access check before starting the UI; costs one short model response.
        model.invoke("Reply with the word ready.")
        ui = build_ui(TopicAgent(model, runtime.saver))
        ui.launch(share=False)
    finally:
        runtime.close()


if __name__ == "__main__":
    main()
