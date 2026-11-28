from __future__ import annotations

import json
import runpy
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK_PATH = ROOT / "notebooks" / "topic_chatbot_colab.ipynb"
BUILDER_PATH = ROOT / "notebooks" / "build_topic_chatbot_notebook.py"


def test_notebook_is_generated_synchronized_inline_and_cleared():
    builder = runpy.run_path(str(BUILDER_PATH))
    expected = builder["build"]()
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    assert notebook == expected
    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    for index, cell in enumerate(code_cells):
        compile("".join(cell["source"]), f"topic_chatbot_colab:cell-{index}", "exec")
        assert cell["outputs"] == []
        assert cell["execution_count"] is None
        source = "".join(cell["source"])
        assert "from topic_chatbot" not in source
        assert "import topic_chatbot" not in source
    tags = {tag for cell in code_cells for tag in cell["metadata"].get("tags", [])}
    assert {"inline-graph", "inline-persistence", "inline-ui", "gradio-launch"} <= tags
