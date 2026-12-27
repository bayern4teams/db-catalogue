# p19 — speed, phase by phase (algorithm-first, per owner D17)

Owner ask (2026-12-27): "run deep research to find how could we increase speed
in each phases and steps... all teams complain about low speed" — codebase
audit + external research (web/GitHub/docs) done; two research reports
(`~/.hermes/cache/delegation/live/deleg_7f908fff/task-0.log`, `task-1.log`);
every load-bearing code claim re-verified by the lead (I4) at `715686d`.
Decisions binding this plan — D15: "all of them" (scan, API, model path all
real); D16: bounded parallelism per source OK ("e.g. 4 workers, configurable");
D17 (verbatim): "first don't increase resource. we should first improve our
algorith and our code not resources" — so every fix below is code/config, and
anything needing more memory/CPU is explicitly parked with a measurement gate.

## Tier A — measured-in-production, tiny change, first in the wave

A1. **Builder review timeout 20 s → 60 s + don't abort the batch on first
    failure.** `builder/config.py:28` default 20; `deploy/config/builder.toml`
    `[builder.review]` sets none; the requester config comment records the SAME
    vLLM at ~12 s measured / >20 s with context, and the live snapshot's
    `partial_reasons = MODEL_TIMEOUT + MODEL_REVIEW_FAILED` is exactly this
    bug (requester already carries its 60 s fix — an asymmetric half-fix).
    `reviewer.py::review_candidates` runs ≤4 sequential batches and the first
    failure aborts the rest → whole review fails. Fix: deploy config line +
    per-batch failure isolation (a failed batch keeps those candidates
    name-evidence-only, the rest proceed). Effect: the snapshot stops going
    `partial` every refresh — this is also p3's best freshness win, free.
A2. **Scan budgets: raise per source in `deploy/sources.toml` `[defaults]`.**
    `collectors/config.py:40-42` `max_queries=50`, `max_objects=1000`,
    `max_fields=10000`; MongoDB costs ~3-4 queries/collection ⇒ a scan
    DIES at ~12-15 collections (`BUDGET_EXHAUSTED`, no bundle). Part of the
    "low speed" complaint is scans refusing to finish. Set e.g.
    `max_queries = 5000` (each query still bounded by
    `read_timeout_seconds=10`); error text already instructs the operator
    (runtime.py `_format_skipped`). Config-only, zero code.
A3. **Wake-don't-poll worker handoffs.** `scan_poll_seconds`/`poll_seconds`
    5.0 defaults; accept-API and worker share the process, so up to ~10 s of
    dead sleep per refresh. `threading.Event` set on queue insert, poll kept
    as fallback timeout; sqlite stays the source of truth. −≤10 s every
    refresh.

## Tier B — algorithmic scaling fixes (the D17 tier)

Small data hides all of these — they matter at the 100k-field scale sources
are headed for.

B1. **Search stops re-validating the whole snapshot per query.**
    `requester/search.py:53` → `read_artifact` per call: sha256 + pydantic of
    every row + parent loops on EVERY search and every ask. The STALE_INDEX
    check needs only the manifest bytes: digest-compare `manifest.json`
    against the stored digest, validate the manifest alone. Query cost
    returns to O(query). Same stale semantics, same trust boundary (the
    index is built from the same verified read at reindex time).
B2. **Planner graph cache + same manifest-only freshness.**
    `planner/graph.py::load_graph` parses `graph.json` AND `read_artifact`s
    the whole snapshot on every join-paths/lineage/plans call. Cache parsed
    graph in-process keyed (mtime, size); replace the snapshot re-read with
    the B1 manifest check.
B3. **Builder candidate generation: kill the quadratic.**
    `builder.py:788-846` tests every field against every unique parent
    (O(F×U) ≈ 10⁹ pair tests at 100k fields), each recomputing
    `config.pair_allowed` (rebuilds group sets per call) and a string-scan
    `type_family`. Precompute `type_family` per field; bucket unique parents
    by (type_family, source); exact-stem index for the no-suffix branch.
    Candidate set must stay IDENTICAL — golden tests gate it (that is the
    design, not an accident). Expected order: large multiplier at scale
    (exact factor = measure with the benchmark below, do not promise).
B4. **Stop validating rows 2-4× on write and index.**
    `artifact.py::write_artifact:187-198` dumps+validate_rows+canonicalizes
    every record (models were already validated at construction — dicts still
    validate); the final `read_artifact` stays (it is the seal).
    `index_snapshot` validates each edge twice (search.py:250, :297) and
    walks nodes 4× with `model_dump` round-trips. Single-pass, typed models
    throughout. ~⅓ write CPU + ~2× cheaper reindex (measure, don't promise).
B5. **Answer route made flat.** `answer_question` fans out per question, each
    helper opening sqlite; `_visible_edges` (search.py:583-600) json-loads
    EVERY relationship row per question; `search()` materializes all matches
    then slices in Python (no SQL LIMIT). Fix: cache visible edges per
    `snapshot_digest` in-process (invalidation = the B1 digest change); push
    `LIMIT/OFFSET` into SQL when no post-filter is set; reuse one
    OpenAI-compatible client instead of rebuilding per question
    (answer.py:343-348).

## Tier C — scan wall-time (the biggest end-to-end numbers)

C1. **Profile from statistics, not from scans (the headline algorithm
    change).** PG today charges one whole-column aggregate PER COLUMN
    (`_profile_formats_postgresql` runtime.py:728+) and one tokenize per
    table. `pg_class.reltuples` gives row counts; `pg_stats.null_frac` /
    `n_distinct` give null fraction, distinct estimate, uniqueness
    (n_distinct=-1 ⇒ unique) from ANALYZE — the customer's own autovacuum did
    the sampling, our read is catalog-only. `Profile.method` becomes
    `"pg_statistics"` with the stats timestamp as freshness; measured profiles
    stay as fallback when stats are absent (`reltuples=-1`) or when the
    column needs format-shape shares pg_stats cannot give. **G1 GUARANTEE —
    stated in writing because it is the one guarantee-breaking trap in the
    whole research: never read `pg_stats.most_common_vals` or
    `.histogram_bounds` — they are LITERAL SAMPLED ROW VALUES (DataHub hit
    exactly this and had to exclude pg_stats relations, datahub PR #19655).
    Whitelist numeric columns only; a test asserts no pg_stats text columns
    ever enter a bundle.** ClickHouse: `system.tables.total_rows` + a
    bounded `uniqCombined` probe (returns a number; nothing rows-like ships).
    Ties into p6 (profiles exposed), p7 (sample-size honesty: stats-based
    profiles make the first-N bias story better, not worse), p11.
C2. **Bounded parallel per source (owner D16).** A small worker pool
    (default 4, per-source config knob) over namespaces/table-chunks for the
    remaining scan-time work (format profiles where measured, tokenizing,
    CH per-database work, Mongo per-collection), each worker its own pooled
    connection, total queries still metered by `Budget` (D16's governor).
    Sequential stays the TOML default; parallelism is opt-in per source.
    Customer-load rule: bounded pool = the only concurrency; never tune the
    customer's server (their `max_parallel_workers` is not ours to touch).
C3. **Delta scans.** Skip tables that did not change since the last scan:
    PG `pg_stat_user_tables` counters + a per-schema DDL-row hash (one query,
    compare, re-scan changed schemas only; PG has NO per-table DDL timestamp —
    hashing is the substitute); ClickHouse has `metadata_modification_time`
    in `system.tables` (perfect key). Stats counters can be reset — treat a
    reset as "changed" (conservative). A full reconciliation every N runs
    (OpenMetadata's documented contract: incremental frequent, full periodic;
    deletions flagged, never silently dropped). Persist per-source checkpoint
    state in the collector's sqlite (existing pattern). This turns "refresh"
    from full re-scan into a diff.
C4. **LLM review feeding discipline (no hardware change).** Reviews are ≤4
    sequential 5-candidate calls; the same engine answers interactively.
    Send review work so vLLM's continuous batching can pack it (one batched
    submission of all pending candidates, bounded concurrency — the client
    currently underfeeds the scheduler); request priority so a user `ask`
    outranks background review (vLLM priority scheduling is config on the
    vLLM side, request field on ours); put the invariant review instructions
    FIRST in the prompt and the varying column block LAST so automatic prefix
    caching skips re-prefill for every candidate. Cap review output tokens
    (verdicts are short JSON; decode dominates). Speculative decoding on the
    vLLM box is a vLLM-side option the owner can decline — it does not change
    outputs (lossless verification), but it is a server config so it waits
    for a vLLM window and is NOT part of this wave.

## Tier D — parked behind measurements, per D17 (no resource increases now)

D-parked-1. **`ArtifactLimits.max_records = 100_000`**
    (`contracts/artifact.py:79-82`) hard-FAILS (not slows) the whole pipeline
    once nodes.jsonl exceeds 100k records; `max_file_bytes=64 MiB` same. The
    honest fix is a raise + container memory raise together — D17 parks it
    until Tier B/C land and the benchmark shows where memory actually goes.
    Flagged to the owner as the known wall before true 100k-field sources.
D-parked-2. **`DBIG_MEM_LIMIT=1g`/service (compose:27)** and the builder's
    in-memory token sets (≈1.6 GB at 100k sampled fields if sampling turns on)
    — same treatment: measure, then ask.
D-parked-3. **MinHash/Theta sketches replace raw token sets for containment**
    (fixes the inclusion-exclusion accuracy cliff at low overlap — the exact
    regime where false candidates live; HLL-union intersection error is
    "often terrible" per DataSketches; MinHash estimates containment directly,
    Broder 1997). Sketches are hashes-only (G1/G2 safe) and much smaller than
    256-token sets. Bundled with p7's rollout after p7's gates pass, because
    it changes the evidence math and needs its own replay gate.

## Fact bank the teams should know (measured, verified)

- **Sampling is OFF end to end today** (`requester.toml allowed_capabilities
  = ["metadata"]`; no `sample_rows` anywhere in deploy): no value tokens
  exist, so `_overlap` is always `value_overlap_not_measured` and NO edge can
  ever reach `verified` from measurement. The merge-engine asks #1/G-1 and the
  msg#3 ask 2 are capability decisions first, code second — enabling
  `sample` per source is a config change gated on p7 landing fair sampling.
- **The benchmark harness already exists**: `scripts/scale_benchmark.py`
  (10 sources × 200 objects × 1000 fields on real servers, per-step wall time
  and peak memory, queries-used, and proposal counts). Speed work is NOT allowed
  to claim improvements without running it before/after on the bench box
  (ours — we may run it hot there; customer sources stay at D16 bounds).
- Config knobs raisable today without code (audit table in the research log):
  budgets, timeouts, poll intervals, `max_requests_per_minute=60`, planner
  limits, review `max_candidates/batch_size`.

## Steps (inside the single wave, after their host workstreams)

1. A1-A3 first (tiny, independent): config + event-wake + batch isolation,
   each with a failing test first (A1: review survives one batch failing and
   the manifest no longer carries MODEL_REVIEW_FAILED on a healthy model —
   vLLM is the mocked boundary per L5).
2. B1-B2 freshness-check rework + graph cache (cache invalidation tests:
   reindex swap, corrupt bytes, same-size rewrite via mtime+size+manifest
   digest).
3. B3 quadratic kill — golden candidate-set identity test BEFORE merging
   (the replay-gate pattern from p7).
4. B4/B5 redundancy + LIMIT pushdown + client reuse.
5. C1 pg_stats profiles: contract `Profile.method` value + ADR + THREAT_MODEL
   line (the MCV prohibition verbatim) + a test that seeds a sensitive
   `most_common_vals` fixture and asserts it appears nowhere in bundles.
6. C2 parallel pool knob (default sequential) + budget metering test.
7. C3 delta scan + checkpoint store + "reset counters ⇒ rescan" test + the
   every-N-full-reconcile rule (N in config).
8. C4 review batching/prompt order/priority field; measure review wall-time
   before/after.
9. Run `scripts/scale_benchmark.py` before Tier B and after Tier C on the
   bench box; paste the phase table into the commit message and TODO; any
   claim in this file that the benchmark contradicts gets corrected there,
   not here.

Effort: A = S; B = M; C1/C3 = M-L; C2/C4 = S-M. Docs (J13): ADR for C1
(profiles-from-stats + MCV prohibition), THREAT_MODEL, TECHNICAL_IMPLEMENTATION
(config knobs + method values), USER_MANUAL (budgets, sample capability),
API.md untouched (no route changes here except B5 internals).
