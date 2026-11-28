from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "stage3_inventory_agent.ipynb"


def test_generated_notebook_is_self_contained_and_outputs_are_clear():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cells = notebook["cells"]
    assert notebook["nbformat"] == 4
    assert len(cells) >= 20
    code_cells = [cell for cell in cells if cell["cell_type"] == "code"]
    assert all(not cell.get("outputs") and cell.get("execution_count") is None for cell in code_cells)
    assert all("inventory_agent" not in "".join(cell["source"]) for cell in code_cells)
    tags = {tag for cell in code_cells for tag in cell.get("metadata", {}).get("tags", [])}
    assert {"stage3-source-service", "stage3-source-checkpointing", "stage3-source-graph",
            "stage3-source-runtime", "stage3-scripted-smoke", "stage3-reconnect",
            "stage3-reset", "stage3-clock", "stage3-receive", "stage3-close"} <= tags
    assert "temperature=" not in "\n".join("".join(cell["source"]) for cell in code_cells)


def test_stage4_cases_and_operator_flow_are_inline():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    tagged = {tag: "".join(cell["source"]) for cell in notebook["cells"]
              if cell["cell_type"] == "code"
              for tag in cell.get("metadata", {}).get("tags", [])}
    assert {"stage4-cases", "stage4-reset", "stage4-run", "stage4-acceptance", "stage4-discussion"} <= set(tagged)
    for scenario in ("disruption", "anomaly", "consolidation", "budget", "injection"):
        assert f'"{scenario}"' in tagged["stage4-cases"]
    assert "PEN-BLU:2026-02-14" in tagged["stage4-cases"]
    assert "$750" in tagged["stage4-cases"] and "$620" in tagged["stage4-cases"] and "$130" in tagged["stage4-cases"]
    assert "10,000" in tagged["stage4-cases"] and "global optimum" in tagged["stage4-cases"]
    assert "reset_scenario" in tagged["stage4-reset"] and "uuid.uuid4()" in tagged["stage4-reset"]
    assert '"NOT RUN"' in tagged["stage4-acceptance"]


def test_generated_source_cells_match_python_sources():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cells = {tag: "".join(cell["source"]) for cell in notebook["cells"]
             if cell["cell_type"] == "code"
             for tag in cell.get("metadata", {}).get("tags", [])}
    assert cells["stage3-source-service"] == (ROOT / "inventory_agent" / "service.py").read_text(encoding="utf-8")
    assert cells["stage3-source-checkpointing"] == (ROOT / "inventory_agent" / "checkpointing.py").read_text(encoding="utf-8")
    assert cells["stage3-source-graph"] == (ROOT / "inventory_agent" / "graph.py").read_text(encoding="utf-8").replace(
        "from .service import InventoryService\n", ""
    )
    runtime = (ROOT / "inventory_agent" / "runtime.py").read_text(encoding="utf-8")
    for statement in (
        "from .checkpointing import open_checkpoint_store\n",
        "from .graph import create_agent, openai_model_from_env\n",
        "from .service import InventoryService, get_service_from_env\n",
    ):
        runtime = runtime.replace(statement, "")
    assert cells["stage3-source-runtime"] == runtime
    lock = (ROOT / "requirements-stage4.lock.txt").read_text(encoding="utf-8").splitlines()
    setup = cells["stage3-setup"]
    assert all(line in setup for line in lock if line.strip())


def test_inline_graph_runs_isolated_without_repository_modules():
    # -I excludes the working directory and PYTHONPATH: only the notebook's
    # embedded source and installed pinned third-party packages are available.
    harness = r'''
import json, sys, types
from pathlib import Path
n=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
module=types.ModuleType("stage3_inline_test")
sys.modules[module.__name__]=module
ns=module.__dict__
ordered=("stage3-source-service","stage3-source-checkpointing","stage3-source-graph","stage3-source-runtime","stage3-scripted-smoke")
for tag in ordered:
    cell=next(c for c in n["cells"] if tag in c.get("metadata",{}).get("tags",[]))
    exec(compile("".join(cell["source"]), f"<notebook:{tag}>", "exec"), ns)
'''
    completed = subprocess.run(
        [sys.executable, "-I", "-c", harness, str(NOTEBOOK)],
        cwd=ROOT.parent,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "PASS: scripted model" in completed.stdout


def test_checkpoint_uri_requires_ssl_session_pooler_and_timeout():
    harness = r'''
import json, sys
from pathlib import Path
n=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
c=next(c for c in n["cells"] if "stage3-source-checkpointing" in c.get("metadata",{}).get("tags",[]))
ns={"__name__":"__stage3_uri_test__"}
exec(compile("".join(c["source"]), "<checkpoint-source>", "exec"), ns)
valid="postgresql://postgres.ref:pw@aws-0-us-east-1.pooler.supabase.com:5432/postgres?sslmode=require"
ns["_validate_session_pooler_uri"](valid)
changed=ns["_connection_uri_with_timeout"](valid)
assert "connect_timeout=10" in changed and "sslmode=require" in changed
for invalid in (valid.replace(":5432", ":6543"), valid.replace("aws-0-us-east-1.pooler.supabase.com", "db.ref.supabase.co"), valid.replace("?sslmode=require", "")):
    try: ns["_validate_session_pooler_uri"](invalid)
    except RuntimeError: pass
    else: raise AssertionError("invalid URI configuration accepted")
print("PASS: session-pooler host, port 5432, and SSL URI checks")
'''
    completed = subprocess.run(
        [sys.executable, "-I", "-c", harness, str(NOTEBOOK)],
        cwd=ROOT.parent,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "PASS: session-pooler" in completed.stdout
