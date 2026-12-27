# p7 — trusted sampling ("option D"): per-engine sampling method + per-request sample size

Ask covered: msg#1 #1 (reservoir/random value sampling; configurable sample
size within the scan budget). Owner decision D2: full option D **including**
the ScanRequest change. Status today: **first-N rows only; option D is our own
documented promise.**

## Current state (verified at 30a750a)

- All three collectors read `LIMIT config.sample_rows` from the front:
  PostgreSQL `_tokenize_postgresql` (`sample_method="first_rows_limit:N"`,
  `complete=len(rows)<N`), ClickHouse `_tokenize_clickhouse`, MongoDB
  `discover_mongodb` (`first_documents_limit:N`, byte-cut capped).
  The rationale docstring (`§20`, TECHNICAL_IMPLEMENTATION §8a, docs/LESSONS
  row 2026-09-27) rules out `ORDER BY random()` and TABLESAMPLE+LIMIT —
  production harm / neither cheap nor unbiased.
- The bias is known: `sample_method` travels with every number, and
  `dbig_builder.config::B_TRUSTED_SAMPLE_METHODS = ("random_sample",
  "hash_range")` exists precisely to wait for a collector that emits a fair
  sample — "No collector emits such a sample yet". Until one does, the
  conclusive-zero drop (option B, TECH Impl §option B) is dormant and
  cross-source candidates built on first-rows overlap misbehave — exactly the
  21–27% artifact their msg#1 describes.
- `sample_rows` is per-source operator TOML (collectors config); the signed
  `ScanRequest` (`extra="forbid"`) carries `capabilities(metadata|sample|
  history)` but no sampling parameter; `collectors.scan::process_next` sets
  `sample_rows = config.sample_rows if "sample" in request.capabilities
  else 0`.

## Design

**Method (per engine, row-level, still ONE bounded read per table — the §20
constraint survives; row-level randomness is sufficient for option B, whose
formula assumes the parent's read values are a random subset):**

- PostgreSQL: `TABLESAMPLE SYSTEM(p) LIMIT n` vs BERNOULLI vs a
  `md5(...)` bucket predicate. SYSTEM is page-level (cheap IO, cluster bias);
  BERNOULLI reads every row (no IO saving); hash-bucket scans until n match.
  **Benchmark gate before choosing** (D3): run all three against the CI-pinned
  server at 1M rows, record read bytes + wall time + distinct-value overlap
  vs truth, choose on measurement, record in docs/LESSONS + TECH Impl §8a.
  Expected shape: SYSTEM for large tables, plain LIMIT (today's behavior,
  labelled) below a row threshold.
- ClickHouse: `SAMPLE n` when the table declares `SAMPLE BY` (engine-native,
  unbiased by key hash); otherwise the key-hash predicate
  `cityHash64(<primary key expression>) % 1000 < k LIMIT n` with
  `max_threads`/time bounded — measure; fall back to labelled first-rows where
  neither is safe (their linkedin stacks will tell us which shape reality is).
- MongoDB: `$sample` (server-side, documented bounded algorithm) replacing
  `find({}).limit()` inside the same byte cap.
- `sample_method` values become exactly `random_sample:<n>` /
  `hash_range:<n>` / `first_rows_limit:<n>` (the reserved names —
  `B_TRUSTED_SAMPLE_METHODS` then wakes option B automatically).
  `complete` semantics unchanged.

**Activation review (behaviour change!):** once a trusted method ships, option
B starts dropping zero-overlap candidates on real data. Before merge: replay
the run-20261014 evidence set (the F11 replay already in docs/LESSONS) and
report: candidates dropped, owner-true pairs lost (must be 0), tier counts —
to the owner, with the option-B `min_expected_shared` threshold listed. If any
owner-true pair is lost, the gate blocks the merge (L1 spirit).

**Per-request sample size (their full ask):**

- `ScanRequest` gains `sample_rows: int | None = None` (optional, `ge=1,
  le=100000`); effective size = `min(request.sample_rows ?? config.sample_rows,
  config.max_sample_rows_ceiling)` (new operator ceiling, default today's max
  observed value); honored only with the `sample` capability (capability check
  already gates the read; a request for size without capability is ignored,
  noted in the receipt).
- Compatibility (the risky part — `sign_scan` canonicalizes the whole request,
  `extra="forbid"`): the new field must serialize to **no bytes** when absent
  so old signatures still verify; test: signature produced by the pre-change
  model (fixture bytes committed) verifies on the new code, and a request
  setting the field fails on the old reader cleanly (documented rollout order:
  collector/builder/requester upgrade together — same release, same box).
  Export `scan-request.schema.json`; if Pydantic serialization makes
  absent-equals-empty impossible, bump `IR_VERSION` minor instead — decided by
  that test's outcome, recorded in the ledger.
- The collector's refusal rules (request widened after signing — the live
  test `test_live_scans.py` pins this) must also refuse a `sample_rows`
  larger than what was signed: it's inside the signed payload now, so this is
  automatic; add the pinning test.

## Steps

1. Contract first: model change + signature-compatibility fixtures (red→green).
2. Benchmarks (throwaway script under scratch, results committed to
   docs/LESSONS + the choice in TECH Impl §8a; script itself not committed
   unless it stays useful — `scripts/scale_benchmark.py` grows a `--sampling`
   mode if it earns it).
3. Per-engine implementation with per-engine live tests (`test_live_tls.py` /
   `test_live_shapes.py` pattern: a 200k-row skewed table where first-rows
   misses 90% of the parent's values — first-rows candidate dies or is
   unverified, sampled candidate's containment lands within the truth's
   interval; that is their exact failure mode as a regression fixture).
4. Replay gate + owner report before merge.
5. Docs: TECH Impl §8a + §option B (no longer "dormant"), DEPLOY (ceiling
   knob), USER_MANUAL (requesting a bigger sample: example scan-request with
   `sample_rows`), API.md regen.

Effort: L (three engines + contract + replay). Risk: production-load harm is
the thing §20 exists to prevent — the benchmark gate and the operator ceiling
are the mitigation; defaults stay conservative (no per-request override above
the ceiling, ceiling defaults to today's effective limit).
