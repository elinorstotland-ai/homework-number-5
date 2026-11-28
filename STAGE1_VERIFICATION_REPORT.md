# Stage 1 Verification Report

**Date:** 2026-11-28 (Asia/Jerusalem)  
**Supabase project:** `vjpzoqwnuqukpynxvbaz` (`club-chatbot`)  
**Overall:** **BLOCKED** - all runnable Stage 1 checks passed, but Git-history scanning is unavailable because this project directory is not a Git repository. A resolved transitive dependency audit is also unavailable because no lockfile or `pip-audit` is present. Stage 2 has not started.

## 1. Migrations - PASS

The selected project's Supabase migration list returned four applied migrations. The local migration folder contains a matching SQL file for every migration name; there are no extra applied migration names without local SQL and no extra local migration files without an applied record.

| Applied Supabase version | Supabase migration name | Local SQL file | Result |
|---|---|---|---|
| `20261128115623` | `inventory_stage1` | `supabase/migrations/202611280001_inventory_stage1.sql` | PASS |
| `20261128115834` | `inventory_read_rpcs` | `supabase/migrations/202611280002_inventory_read_rpcs.sql` | PASS |
| `20261128120410` | `reject_empty_order_lines` | `supabase/migrations/202611280003_reject_empty_order_lines.sql` | PASS |
| `20261128120539` | `index_exercise_foreign_keys` | `supabase/migrations/202611280004_index_exercise_foreign_keys.sql` | PASS |

Evidence: `supabase_list_migrations` returned exactly those four version/name pairs; local SQL filenames were enumerated from `supabase/migrations/`. No database schema changes were made during this verification.

## 2. Fixture counts and special sale - PASS

Executed a read-only SQL query against the selected project. Expected and actual values matched:

| Check | Expected | Actual | Result |
|---|---:|---:|---|
| Products | 12 | 12 | PASS |
| Suppliers | 4 | 4 | PASS |
| `sales_history` rows | 2,160 | 2,160 | PASS |
| Supplier messages | 5 | 5 | PASS |
| PEN-BLU row on 2026-02-14 | Present and annotated | 920 units; annotation present and states 900 extra boxes | PASS |

The pen row's 920 total is consistent with ordinary daily sales plus the annotated 900-box one-off sale.

## 3. Demo-table security - PASS

Executed SQL checks over all tables in `inventory` and `inventory_checkpoints`, plus all 12 public RPC signatures.

| Check | Expected | Actual | Result |
|---|---|---|---|
| Exercise tables with RLS enabled | 17 of 17 | 17 of 17 | PASS |
| `anon` table CRUD privileges | 0 tables | 0 tables | PASS |
| `authenticated` table CRUD privileges | 0 tables | 0 tables | PASS |
| `anon` / `authenticated` schema usage on `inventory` | Denied | Both denied | PASS |
| `anon` / `authenticated` execution of exercise RPCs | 0 functions | 0 of 12 | PASS |
| `service_role` CRUD on exercise tables | Granted | Granted on all 17 | PASS |
| `service_role` execute on exercise RPCs | 12 of 12 | 12 of 12 | PASS |
| RPCs using `SECURITY INVOKER` | 12 of 12 | 12 of 12 | PASS |

The security advisor reports informational RLS-without-policy notices for the 17 exercise tables. This is intentional: `anon` and `authenticated` have no schema/table grants, and the service role is the authorized caller.

**Separate existing-project finding:** five pre-existing `public` tables (`checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, and `club_conversations`) still have RLS disabled. They were not changed. The Supabase table inspector flags them; a direct ACL query found no SELECT, INSERT, UPDATE, or DELETE privileges for either `anon` or `authenticated` on those five tables. The RLS-disabled advisor finding remains for the existing app tables and should be reviewed separately.

## 4. Order validation and rollback - PASS

Executed [`supabase/tests/stage1_complete_verification.sql`](supabase/tests/stage1_complete_verification.sql) against the selected project. Each invalid call was caught inside a subtransaction; the outer transaction ended with `ROLLBACK`.

| Case | Expected | Actual | Result |
|---|---|---|---|
| Fractional quantity | Rejected | Rejected (`P0001`) | PASS |
| Invalid paper pack size | Rejected | Rejected (`P0001`) | PASS |
| Below-MOQ quantity | Rejected | Rejected (`P0001`) | PASS |
| Single order above the paper SKU cap | Rejected | Rejected (`P0001`) | PASS |
| Changed payload with reused idempotency key | Rejected | Rejected (`P0001`) | PASS |
| Two split paper orders exceeding the cumulative cap | Second order rejected | Rejected (`P0001`) | PASS |
| Order above the shared budget | Rejected | Rejected (`P0001`) | PASS |
| Order count after budget rejection | Zero | 0 | PASS |

After rollback, a separate read-only query confirmed the demo returned to `disruption`, the simulated date remained 2026-03-01, paper stock remained 160, and there were zero purchase orders, order lines, or decision rows. No verification data remains.

## 5. Pinned dependency advisory audit - BLOCKED for the full dependency graph

No package versions were upgraded. The three exact pins in `supabase/requirements-stage1.txt` were checked against version-specific PyPI vulnerability metadata and the upstream LangGraph security advisories.

| Direct pin | Version-specific PyPI metadata | Relevant upstream advisory | Result |
|---|---|---|---|
| `langgraph-checkpoint-postgres==3.2.1` | No vulnerability entries reported | Namespace-prefix issue fixed in 3.1.1; namespace-label issue fixed in 3.1.3. Pin is later than both fixes. | PASS |
| `langgraph-checkpoint==4.3.2` | No vulnerability entries reported | Unsafe JSON checkpoint deserialization affected through 4.1.0; fixed in 4.1.1. Pin is later. | PASS |
| `langgraph==1.2.22` | No vulnerability entries reported | Unsafe msgpack checkpoint deserialization affected through 1.0.9; fixed in 1.0.10. Pin is later. | PASS |

Sources: [PyPI metadata for checkpoint-postgres 3.2.1](https://pypi.org/pypi/langgraph-checkpoint-postgres/3.2.1/json), [checkpoint 4.3.2](https://pypi.org/pypi/langgraph-checkpoint/4.3.2/json), and [LangGraph 1.2.22](https://pypi.org/pypi/langgraph/1.2.22/json); upstream [Postgres namespace advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-47pj-3jcm-6whg), [namespace-label advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-6hmw-9432-67qq), [checkpoint JSON advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-fjqc-hq36-qh5p), and [LangGraph msgpack advisory](https://github.com/langchain-ai/langgraph/security/advisories/GHSA-g48c-2wqr-h844).

Limitations: `pip-audit` is not installed, and this project has no dependency lockfile. The checkpoint-postgres 3.2.1 files also have no PyPI provenance attestation. LangGraph 1.2.24 is available while the project pins 1.2.22; no upgrade was made, per instruction. Direct pins show no published vulnerability entries and are outside the cited affected ranges, but the unresolved transitive dependency versions have not been audited as an installed/locked environment. A complete dependency-tree audit is therefore BLOCKED pending a lockfile or an approved dependency-resolution workflow.

## 6. Credential scan - local PASS; Git history BLOCKED

Scanned all project files for credential-shaped tokens, JWTs, known API-key prefixes, literal credential assignments, database URLs with passwords, and private-key headers. The scan reported **0 matches across 9 project files**; no matched text or secret value was printed.

Git-history scanning is **BLOCKED**: `git rev-parse --is-inside-work-tree` failed because the project root has no `.git` directory and is not a Git working tree. No history was available to scan. This report does not infer that older commits are clean.

## Remaining issues and gate

1. Provide the actual Git checkout/history if historical credential scanning is required.
2. Provide or approve a resolved lockfile/audit workflow to check transitive package versions. No packages were changed.
3. Review the five pre-existing `public` tables with RLS disabled; current direct role-grant checks show no CRUD access for `anon` or `authenticated`, and those tables were left untouched.

**Stage 1 verification is not fully clear to proceed:** the live database and direct-pin checks passed, but Git history and the complete dependency graph remain unverified. Stage 2 has not been started.
