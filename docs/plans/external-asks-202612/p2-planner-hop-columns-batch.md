# p2 — planner: structured hop columns, direction, and a batch route

Asks covered: msg#4 strong 2 (join columns as fields, not SQL text), msg#4
strong 3 (direction), msg#4 strong 5 second half (batch route).
Status today: **partial — hop data exists on edges but is not in the
join-paths response; no batch.**

## Current state (verified at 30a750a)

- `dbig_planner.paths::find_paths` returns per path: `path_id, kind,
  entity_kind, object_ids|field_ids, edge_ids, evidence_ids, status,
  snapshot_digest, limitations, warnings`. No per-hop join columns.
- Join columns exist as the `field_pairs` extra on edges (builder writes
  `[child_field_id, parent_field_id]`); `dbig_planner.plans` reads them at
  compile time (`plans.py` renders the SQL / `$lookup` from `field_pairs`), so
  the numbers are there — the response just never shows them, and callers
  parse SQL (their complaint, correct).
- Direction is positional-only: `from_id` is the child (FK holder) —
  `dbig_builder.builder` sets `from_id` to the constraint owner / candidate
  child; `schemas/ir-v1/edge.schema.json` says nothing about it.
- No batch route anywhere (the only batching in the stack is
  `POST /v1/builder/assemblies`'s `bundles` list).

## Design

1. **Hop block.** Each path item gains `"hops": [...]`, one entry per edge in
   traversal order, in path direction: `{edge_id, kind, status,
   from_id, to_id, child_id, parent_id, columns: [[child_field_id,
   parent_field_id], ...]}`. `from_id`/`to_id` are traversal order;
   `child_id`/`parent_id` are FK direction, which for a reverse traversal
   differ from `from`/`to` — this is exactly the ClickHouse sorting-key
   confusion they hit (`person_skills (person_id, skill_name)`). Field ids,
   not names, matching `plans`' cross-source `field_pairs` convention; names
   stay the catalogue's job (p1).
2. **Direction documented once.** `docs/API.md` header + the planner route
   description: "`from`/`child` = the side holding the foreign key". Also add
   the same wording to `edge.schema.json` via the Edge model docstring before
   the export (p5 re-exports).
3. **Batch route.** `POST /v1/join-paths/batch` (scope `plan`): body
   `{requests: [{from, to, ...same params}], max 20}`; response
   `{ir_version, snapshot_digest, completeness, results: [{request_index,
   status: found|unavailable|error, paths|diagnostics}]}`. It runs
   `find_paths` per pair in-process (no fan-out, no new queue); a failing pair
   is a typed per-pair error, never a whole-call failure. 413 above 20 pairs
   (matches the existing body rules).

## Steps

1. Failing tests in `tests/test_planner.py`: hop block equals the `field_pairs`
   of the path's edges with child/parent labels correct for a reversed
   traversal; batch route returns 3 paths + 1 typed `PAIR_NOT_FOUND` in one
   call; batch of 21 → 413; rate limit applies per call (not per pair) —
   assert in `tests/test_service_security.py` style.
2. Implement `hops` in `find_paths` (the selected link dicts already carry
   `field_pairs`, `from_id`, `to_id` — this is a reshape, no new data).
3. Implement the batch route as a loop over the existing handler; keep the
   single-pair route byte-identical (their tools parse it today).

## Docs

API.md regenerates; USER_MANUAL §join-paths gains one "read a hop" example
(the ClickHouse composite-key case from their message). No contract/guard
change beyond the scope entry.

Effort: S–M. Risk: response schema grows additively — additive-only promise
stated in USER_MANUAL §compat (if such a section does not exist, p5 adds it).
