# Curious Minds Club Chatbot

A separate implementation of the LangGraph topic-chatbot assignment. It does not replace the inventory-agent homework in the repository root.

The assignment's final Codex prompt is at `../prompt.md`.

## Run locally

1. Use Python 3.12 and install `requirements.lock.txt`.
2. The migration `../supabase/migrations/20261128142852_topic_chatbot_checkpoint_schema.sql` was applied to the explicitly selected Supabase project as version `20261128142852`.
3. Set `OPENAI_API_KEY`, `OPENAI_MODEL`, and `SUPABASE_DB_URL` in the shell environment. Never commit a `.env` file.
4. Run from the repository root: `python -m topic_chatbot.app`.

The app uses one chatbot node and PostgresSaver. The app's saved conversation list is derived from checkpoints. Local launch does not create a public Gradio share link; the Colab demo explicitly offers the assignment's share-link behavior and warns not to share it publicly.

## Tests

Run `python -m pytest -q`. The PostgreSQL test is skipped unless `TEST_DATABASE_URL` points to an explicitly configured empty disposable database. Never use the selected Supabase database as the integration-test database.

Live model/Colab checks and the final personal reflection remain to be completed by the student.
