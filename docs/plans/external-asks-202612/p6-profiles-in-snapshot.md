# p6 — profiles into the snapshot + `GET /v1/catalogue/fields/{id}`

Ask covered: msg#3 item 1 (profile read-through — "no API route returns them"),
msg#5's acceptance bar philosophy (value + method + scope + freshness, never a
bare number). Owner decision D3: full profiles into the snapshot + a fields
route. Status today: **Profile model complete, profiles ship in collector
bundles only, builder discards them after use, no route.**

## Current state (verified at 30a750a)

- `dbig_contracts.models::Profile` — full field list (method
  `source_statistic|sample`, `stats_updated_at`, `null_fraction`,
  `distinct_estimate`, `uniqueness`, length/format shares, `formats`,
  `values_complete`...); docstring: "No raw value ever appears here."
- Collectors write `profiles.jsonl` into every bundle
  (`_profile_postgresql`, ClickHouse `_probe_profile`, MongoDB from the
  documents it already samples). `profiles.jsonl` is a COLLECTOR_FILE and in
  `MODELS`, but `SNAPSHOT_FILES` is `("nodes.jsonl","edges.jsonl",
  "evidence.jsonl","runs.jsonl")` — profiles are not in the snapshot.
- `dbig_builder.builder::assemble` holds `field_profiles` in memory for
  inference and writes no copy. `dbig_builder.render::render` re-reads
  profiles from separately passed verified bundles — the only reader today.
- Requester has no fields route; the search `entries` table carries no profile
  numbers (verified columns).

## Design

1. **Snapshot gains `profiles.jsonl`.** `SNAPSHOT_FILES += ("profiles.jsonl",)`
   and `MODELS["profiles.jsonl"] = Profile`; `assemble` copies every profile
   record from the accepted bundles verbatim (one per field, last bundle wins
   per field — same precedence the inference uses), keyed and signed like every
   other file. Rationale for the file-set change (goes in the commit message
   and ARCHITECTURE data-contract section): profiles are value-free, already
   signed at source, and are the answer to a first-class read question — the
   same reason `evidence.jsonl` is in the snapshot. `read_artifact` gains the
   referential check: every profile's `field_id`/`object_id` must exist in
   `nodes.jsonl` (dangling-profile raises, matching the existing dangling
   checks). Size: profiles are bounded, metadata-shaped (~74 fields measured
   live at scale benchmark) — snapshot grows well under 2×.
2. **Requester index.** `index_snapshot` stores profiles in a `profiles` table
   (field_id → body JSON); `INDEX_VERSION` bump; field-kind entries unchanged
   (no search-row bloat — D3 chose the route, not row-inflation).
3. **Route** `GET /v1/catalogue/fields/{field_id}` (scope `search`):
   `{ir_version, snapshot_digest, completeness, as_of, entry: {...}, profile:
   {...}|null}` — the entry row as search returns it plus the verbatim Profile
   record (method + freshness ride inside it, their acceptance bar). Unknown id
   → 404 `FIELD_NOT_FOUND` (typed, declared in p5's error map). Field ids are
   stable ids from search rows/`columns` bodies; document how to find them.
4. **render simplifies:** reads profiles from the snapshot instead of extra
   bundle arguments (drop the `_verified_bundles` profile dependency; keep the
   bundle path for the linkage proof tests).

## Steps (TDD order)

1. Failing tests: builder snapshot contains every bundle profile, verbatim
   (`model_dump` equality); `read_artifact` refuses a snapshot with a
   dangling profile; golden artifacts regenerated deliberately in one named
   commit ("golden: snapshot gains profiles.jsonl, decision D3"); fields route
   200 with profile == the snapshot row for a fixture field, 404 typed for a
   miss, 401/403 as the rest; `as_of`/digest equal the indexed snapshot (rides
   on p3).
2. Implement; regenerate schemas (`profile.schema.json` unchanged content —
   assert).
3. Docs (J13): TECHNICAL_IMPLEMENTATION data-contract section (snapshot file
   set), ARCHITECTURE data-contract pointer, USER_MANUAL example call, DEPLOY
   (reindex note; disk budget line in the scale notes).

Effort: M. Risk: any external consumer that hashes snapshot bytes must notice
— these plans are the notice; the ER team said they consume HTTP, not the
volume, for their integration. IR_VERSION stays "1.0" (additive file, readers
treat a missing `profiles.jsonl` as an older snapshot — do NOT add it to
`OPTIONAL_COLLECTOR_FILES`; a missing file in a **snapshot** means an old
snapshot and the requester answers fields as `profile: null`).
