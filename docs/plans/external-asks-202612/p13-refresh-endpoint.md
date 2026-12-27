# p13 — one-call refresh: `POST /v1/builder/refresh` + the machine-readable sequence

Ask covered: msg#5 ask 4. Owner decision D5: build the endpoint; their
zero-cost fallback (published sequence + bundle-naming rule) ships with it as
the documented core the endpoint implements. Status today: **five manual
calls (DEPLOY step 9); this plan makes them one job, not a new capability.**

## Current state (verified at 30a750a)

DEPLOY.md step 9 sequence: (1) `POST requester:8443/v1/scan-requests` per
source (adapter `http`) → `queued`; (2) poll `GET collector:8441/
v1/collector/scan-requests/<id>` → `complete` (p3 moves this behind the
requester receipt); (3) `POST builder:8442/v1/builder/assemblies
{"bundles":[<scan request ids>]}` — **bundle dirs are named by scan-request id
(the naming rule they asked for: `collectors.scan::process_next` writes
`<bundle_root>/<request.id>`, builder validates names)**; poll
`GET /v1/builder/assemblies/<job>`; (4) `POST requester:8443/v1/catalogue/
reindex` + `POST planner:8444/v1/planner/graph` (both answer the same
`snapshot_digest`); (5) verify. Builder already keeps per-source state
(`state.py::source_state` keeps the last complete bundle when a rescan is
partial) — that is the existing "current bundle of each source" registry.

## Design

- **Endpoint:** `POST /v1/builder/refresh` (new scope `refresh`)
  `{source_id, namespaces?, scan_reason?, capabilities:["metadata"],
  sample_rows?}` → 202 `{id, status:"queued"}`; poll
  `GET /v1/builder/refreshes/{id}` → `{id, status, steps: [{name:
  scan|assemble|reindex|graph, status, typed_error?}], snapshot_digest?,
  completeness, partial_reasons?}`. Queue + crash requeue: the existing
  `dbig_contracts.jobs` (the builder's assembly queue) — same pattern, new
  step runner. One refresh per source at a time: a second concurrent call for
  the same source → 409 `REFRESH_IN_PROGRESS`.
- **Step runner is the documented sequence, executed over HTTP** (no cross-
  package imports — the requester/planner/collector stay separate deployments,
  F5 respected because this is *composition over the public API*, one
  capability each): builder config gains a `[refresh]` section:
  `requester_url + requester_token_env`, `planner_url + planner_token_env`,
  `collector_public_url?` (polls the requester receipt after p3, so usually
  unset). The caller key builder uses is issued like any other (p16 issues it)
  with scopes `scan` (requester), `reindex` (requester), `graph` (planner).
  Signing stays in the requester (`sign_scan`) — builder never touches source
  credentials, THREAT_MODEL boundary unchanged, THREAT_MODEL gains the
  builder→requester edge line.
- **Failure typing (their A4):** each step failure is a code on the job
  (`SCAN_FAILED`, `SCAN_TIMEOUT`, `ASSEMBLE_FAILED`, `REINDEX_FAILED`,
  `GRAPH_FAILED`, `STALE_INDEX` after reindex attempt); a failed step ends the
  job (no silent partial refresh); readers keep answering from the previous
  snapshot exactly as today. After success the job record carries the new
  `snapshot_digest` + `completeness` (+ `partial_reasons`, p3).
- **Idempotent by construction:** the scan step mints a fresh
  `id`/`idempotency_key` per run (`refresh-<source>-<n>`); assemble input =
  the per-source current bundles from `state.source_state` + the new bundle —
  the same rule DEPLOY step 9 states in prose, now executed.
- **Doc core:** `docs/REFRESH.md` (or a DEPLOY.md §"Refresh, machine form"):
  the exact five calls with payload defaults, the poll-then-check rule, the
  bundle-naming rule verbatim, and the error code table — what their message
  asked the fallback to contain. The endpoint's step names match the doc's
  step names 1:1 so the doc doubles as the endpoint's spec.

## Steps (TDD order)

1. Failing test with in-process stand-ins for requester/planner/collector
   (L5: these ARE the external boundaries we don't own): happy path leaves
   reindex+graph called with the assemble's digest; collector stand-in fails →
   job fails with `SCAN_FAILED`, assemble never called; concurrent same-source
   → 409; poll shape stable; crash mid-job requeues on restart (jobs.py
   behaviour, pinned).
2. Live test (Docker-gated like `test_live_scans.py`): one real PostgreSQL →
   one call → search answers from the new digest within one poll interval
   (their A4 literal words), `completeness` visible when degraded.
3. Implement runner + `[refresh]` config + compose env wiring; issue builder
   keys in the deploy secrets templates (placeholders only — B6).
4. Docs: REFRESH.md, DEPLOY step-9 pointer, USER_MANUAL, THREAT_MODEL edge,
   and the API.md regen.

Effort: M–L. Sequencing: land AFTER p3 (receipt follow-through — the scan
step depends on it) and p12 (decisions ride the same scope philosophy). Risk:
builder becomes an orchestrator — bounded by scope: it composes HTTP calls,
holds no source credentials, and the endpoint is the *same* sequence, so no
second pipeline can drift (the doc is its spec).
