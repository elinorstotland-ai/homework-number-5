# Final Codex prompt: Curious Minds topic chatbot

Build this as an independent topic-chatbot exercise under `topic_chatbot/`; keep the existing inventory-agent exercise intact.

## Goal and behavior

Create a Google Colab notebook and a small Gradio chatbot for Curious Minds, an after-school center with Astronomy, Cooking, Football, World Geography, and Python Programming clubs. The child selects a club topic. The bot answers only within the currently selected topic; for any other topic it politely refuses and suggests switching clubs. It must also refuse a follow-up about a topic the child switched away from, even if earlier messages remain visible in the same thread.

## Graph

- Use a `TypedDict` state with `messages: Annotated[list[AnyMessage], add_messages]` and `topic: str`.
- Build exactly one `chatbot` node: `START -> chatbot -> END`.
- Make exactly one model call per user turn, with no tools and no router.
- Build a fresh `SystemMessage` from `state["topic"]` inside the node on every turn. Pass `[system, *state["messages"]]` to the model and return only the model reply in `messages`; never store the system message.
- Use `PostgresSaver` and the selected Supabase project's database session-pooler URI. Keep one psycopg connection open for the app lifetime, with `autocommit=True`, `row_factory=dict_row`, `prepare_threshold=0`, and `search_path=topic_chatbot_checkpoints`.
- Create checkpoint tables only after the separately saved schema migration is applied. Pin direct dependencies. Never put credentials in source, prompts, notebook outputs, or Git history.

## Conversations and interface

- Each new conversation gets a UUID `thread_id`; an old conversation keeps its existing ID when reopened.
- Store both `messages` and `topic` in graph state/checkpoints. Read the saved-conversation list from PostgresSaver, not a Python list.
- Use Gradio Blocks with a topic dropdown (at least four choices), chat window, textbox, New conversation button, and saved-conversation dropdown.
- New conversation clears the display and uses a new ID. Opening a saved conversation restores its messages and topic. Changing topic continues the same thread; the new topic governs the next model call.
- Make the conversation list human-readable: topic plus first-question preview, not just a UUID.
- Don't send WhatsApp summaries or add real integrations.

## Notebook, tests, and submission

- Generate a self-contained notebook from these Python sources; Colab must not import repository-local modules or require uploads.
- Read `OPENAI_API_KEY`, `OPENAI_MODEL`, and `SUPABASE_DB_URL` from Colab Secrets. Set the model in one place through `OPENAI_MODEL`.
- Include setup, checkpoint setup and table inspection, graph drawing via `draw_mermaid_png()`, standalone test conversation, Gradio app, restart/restore instructions, and cleanup of the persistent connection.
- Include a scripted unit test proving one node/one call, fresh topic prompts, and that the system message is never stored. Include an isolated PostgreSQL test for list/reopen after a second connection/runtime. Never point integration tests at the selected project; require an explicit empty `TEST_DATABASE_URL`.
- Validate notebook JSON, syntax, cleared outputs, and inline source synchronization.
- After live Colab testing, write a truthful 4–6 sentence reflection. Do not invent observations or claim that prompt-only topic controls are foolproof.

## Changes implemented

- Added the isolated `topic_chatbot/` application while preserving the inventory-agent project.
- Added the one-node topic graph, database persistence, Gradio UI, a generated self-contained notebook, and scripted/isolated PostgreSQL tests.
- Added a private checkpoint schema to the selected Supabase project. The returned migration version and matching local SQL filename are recorded in `supabase/migrations/README.md`.
- Live model/Colab tests, the student's observation-based reflection, a Colab link, and public repository visibility remain for the student to complete.
