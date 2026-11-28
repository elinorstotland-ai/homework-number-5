# Supabase migration record

Project: `vjpzoqwnuqukpynxvbaz` (the user-selected `club-chatbot` project).

| Local migration | Supabase migration version | Status |
|---|---|---|
| `202611280001_inventory_stage1.sql` | `20261128115623` | applied |
| `202611280002_inventory_read_rpcs.sql` | `20261128115834` | applied |
| `202611280003_reject_empty_order_lines.sql` | `20261128120410` | applied |
| `202611280004_index_exercise_foreign_keys.sql` | `20261128120539` | applied |
| `20261128142852_topic_chatbot_checkpoint_schema.sql` | `20261128142852` | applied |

The project already had `public.checkpoints`, `public.checkpoint_blobs`,
`public.checkpoint_writes`, `public.checkpoint_migrations`, and
`public.club_conversations`. They are preserved. The exercise uses separate
`inventory` and `inventory_checkpoints` schemas.

Checkpoint DDL was frozen from `langgraph-checkpoint-postgres==3.2.1`.
The migration uses regular `CREATE INDEX` for the three upstream indexes so
the Supabase migration can run atomically. The checkpoint migration version
rows 0 through 8 are seeded, so the later notebook must verify version 8 and
must not run setup/migrations at runtime.

The initial project advisory also found RLS disabled on the pre-existing
`public.checkpoint_*` and `public.club_conversations` tables. Those tables
contain existing data and were left untouched; the inventory exercise uses its
own RLS-protected checkpoint tables. The separate Curious Minds chatbot uses
the non-API `topic_chatbot_checkpoints` schema; its four checkpoint tables are
created there by pinned `PostgresSaver.setup()` on first run.

Stage 1 verification passed: 12 products, 4 suppliers, 2,160 daily sales,
5 messages, 6 dual-sourced SKUs, 1 annotated PEN-BLU sale, checkpoint schema
version 8, and no persistent test orders. All 17 exercise tables have RLS;
anon/authenticated have no inventory schema/table access or write-RPC execute
privileges, while service_role has the required RPC access. Rollback-only SQL
checks rejected null/empty/fractional quantities, bad packs/MOQs, below-minimum orders,
duplicate lines, changed idempotency payloads, an over-cap order, and a pair
of split paper orders exceeding the 1,200-unit cap. A separate rollback-only
lifecycle check verified the $620 consolidated draft, repeat-safe create/send,
on_order accounting, due receipt, and repeat-safe receipt.
The same check confirmed $750 for three separate Desk orders, $620 combined,
and all-unit discount totals of $525 for 500 pens, $2,400 for 500 paper units,
$11,430 for 100 toner, and $8,580 for 50 chairs.
Two simultaneous budget drafts for 100 toner ($11,430) and 50 chairs ($8,580)
were also issued together; one was accepted and the other rejected for the
shared-budget limit. The demo was reset afterward to `disruption`, with stock
restored and zero orders remaining.

The official checkpoint package release and security advisories were reviewed
on 2026-11-28. The checkpoint pins are `langgraph-checkpoint-postgres==3.2.1`,
`langgraph-checkpoint==4.3.2`, and `langgraph==1.2.22`. They are newer than
the patched minimums in the relevant [checkpoint JSON advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-fjqc-hq36-qh5p)
and [LangGraph msgpack advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-g48c-2wqr-h844).
The Stage 3 notebook should also set `LANGGRAPH_STRICT_MSGPACK=true`, as the
[official package README](https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/README.md)
recommends.

The follow-up performance advisor check no longer reports unindexed foreign
keys. It reports unused indexes on the new tables because the exercise has not
run its scenarios yet; the checkpoint indexes are required by the pinned
checkpointer. The RLS-without-policy notices are intentional for these tables:
anon/authenticated are denied schema/table grants and service_role is the only
API caller.
