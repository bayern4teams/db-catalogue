# p8 — machine-readable referential-integrity defect report

Ask covered: msg#1 #3 (per-source dangling child-id counts + bounded samples,
e.g. `ri_defects.jsonl`; their known example: diffbot
`companyrelation.relatedcompanyid` → 6,175 ids absent from `company`). They
consume it as negative knowledge. Status today: **absent — no code compares
declared-FK values to parent contents** (grep: `dangling` exists only as
snapshot self-consistency checks in `artifact.py::read_artifact`).

## Design principles first (the privacy spine)

1. Raw ids never leave the collector: the dangling *evidence* in a bundle is
   counts + keyed HMAC digests (the `ValueTokens` scheme, models.py). The
   snapshot (the shared, longer-lived artifact) carries **counts only** —
   digests stay in the per-source bundle, which already never leaves the
   trusted volume.
2. Only declared FKs are checked (`DECLARES_FK` exists in the bundle's own
   constraints — both sides are in the same source, same token key, so digest
   sets compare directly). No inference, no candidate FKs.
3. Conclusive-only reporting: a value counts as dangling only when the parent
   side was read **completely** — a full distinct read of the parent column
   (one aggregate statement, the DEC-43 format-profile pattern: budget-charged,
   statement_timeout-bounded, skippable-with-diagnostic on refusal). Child
   side may be sampled: a missing sampled child value is conclusive against a
   complete parent set. An incomplete parent ⇒ no count for that FK, and a
   `RI_PARENT_UNREAD` informational diagnostic says why.

## Design

- **Collector** (runs with the `sample` capability — this is a value-reading
  feature, opt-in by capability exactly like tokens): after tokens are
  computed, per declared FK on hashable column types (the same type families
  format profiles use): parent full-distinct digest read; child digests
  compared; bundle file `ri_defects.jsonl` (new OPTIONAL_COLLECTOR_FILE —
  missing = nothing computed, like `ranges.jsonl`) with one record per FK:
  `{constraint_id, child_field_id, parent_field_id, parent_read: "complete",
  child_compared: n_distinct, dangling_distinct, dangling_fraction,
  dangling_digest_sample: [≤20 digests], method, as_of}` + a new model in
  contracts (`RIDefect`, added to `MODELS`, schema exported). A manifest
  diagnostic code `RI_DEFECTS_FOUND` with the per-source total count (the
  headline they want, e.g. 6,175, is `dangling_distinct` summed — visible
  without reading the file).
- **Builder**: for each declared FK with a conclusive `dangling_distinct > 0`,
  emit an Evidence record `kind="ri_defect"` (metrics = counts +
  parent_read/method/as_of only, no digests) cited on the `DECLARES_FK` edge;
  `as_of` = the scan's `observed_at`. Counts-only ⇒ the snapshot stays
  value-free by construction. p1's relationships route already surfaces the
  cited evidence numbers → negative knowledge reaches every consumer.
  `render.py` shows a "referential integrity" badge (red) on such edges.
- **Zero-defect silence:** an FK with 0 dangling emits no evidence (absence
  then means "complete read, nothing found" — the edge explanation line gains
  "no dangling values measured" when the check ran clean, so absence is
  distinguishable from not-checked).

## Steps (TDD order)

1. Failing live test (`test_live_shapes.py` family): a fixture with 10 known
   dangling FK values → `ri_defects.jsonl` count == 10, digests ≤ cap,
   snapshot evidence carries the count and no digest-shaped strings (assert);
   parent unread → `RI_PARENT_UNREAD`, no evidence; clean FK → explanation
   sentence. Regression fixture for their example: a relation table with ids
   absent from the parent (their 6,175 case, small scale).
2. Contracts: model + `MODELS` + OPTIONAL_COLLECTOR_FILES + schema export;
   `read_artifact` ordering (an OPTIONAL file slot — verify the "artifact file
   set or order mismatch" rule handles optional files as `ranges.jsonl` does).
3. Collector per-engine (PostgreSQL first — their sources are PG; ClickHouse
   same aggregate pattern; MongoDB skipped: no declared FKs).
4. Builder evidence + render + tests (`test_value_evidence.py` sibling).
5. Docs: THREAT_MODEL new boundary line (counts in snapshot, digests
   bundle-only, capability-gated — F4/J9 why); TECH Impl §7b/§8; USER_MANUAL
   "negative knowledge" paragraph.

Effort: M. Depends on: nothing (works today with first-rows child samples too
— child-sampled vs parent-complete is valid); p1 carries it to HTTP; option-D
sampling (p7) later makes the child side more representative, not required.
