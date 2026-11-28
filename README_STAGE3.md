# Stage 3: Colab inventory agent

`notebooks/stage3_inventory_agent.ipynb` is a self-contained Google Colab exercise. It contains the complete application code inline and imports no project-local modules. The notebook is generated from the matching `inventory_agent` Python modules:

```powershell
python notebooks/build_stage3_notebook.py
```

The builder copies the service, checkpoint, graph, and runtime source into tagged notebook cells, then clears all outputs. Run setup in Google Colab with Python 3.12, add `OPENAI_API_KEY`, `OPENAI_MODEL`, `SUPABASE_URL`, `SUPABASE_KEY`, and `SUPABASE_DB_URI` to Colab Secrets, and run the scripted checks before constructing the live runtime. The model is selected only by `OPENAI_MODEL`; no model identifier is embedded in application code.

`SUPABASE_DB_URI` must be the selected project's Supavisor **session** pooler URI (host ending in `.pooler.supabase.com`, port `5432`, and `sslmode=require` or stronger). The runtime keeps one psycopg connection open for the graph session, uses `inventory_checkpoints` as its search path, verifies the pre-applied checkpoint migration versions 0–8, and never runs checkpoint setup or migrations. Reusing the same explicit thread ID after reconnect restores that thread; a scenario reset must create a new ID.

Only the 13 Stage 2 inventory tools are bound to the model. Reset, receipt, clock advancement, SQL, and credentials are operator-only or unavailable. Scenario, reset, outcome, follow-up, clock, receipt, and close actions are separate cells. The optional PostgreSQL reconnection check uses a scripted model and one temporary checkpoint thread; it makes no OpenAI call and deletes the temporary thread afterward.

Run `python -m pytest -q` for local tests. PostgreSQL integration checks require a separately configured disposable test database; the notebook does not use that URL and never substitutes it for `SUPABASE_DB_URI`.
