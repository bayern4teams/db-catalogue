# p1 — `GET /v1/catalogue/relationships` (relationship read-through)

Asks covered: msg#4 strong 1 (list relationships), msg#4 strong 3 (direction),
msg#4 strong 4 + msg#2 G-1 + msg#3 item 2 (value-overlap numbers exposed),
msg#5 ask 1 (verbatim edge corpus, filters, their acceptance bar A1).
Status today: **absent as a route; the body already exists at index time.**

## Current state (verified at 30a750a)

- `dbig_requester.search::index_snapshot` already builds one JSON body per edge
  and stores it in the sqlite `relationships` table: `id, kind, status,
  evidence_tier, from, to, from_source, from_namespace, to_source, to_namespace,
  columns` (name pairs from the `field_pairs` extra), `evidence` (the
  explanation sentence) and, when a `value_containment` evidence is cited,
  `basis, estimate, lower, upper` (`search.py::index_snapshot`, the
  `containment.get(evidence_id)` merge).
- The bodies are reachable only through `POST /v1/catalogue/questions`, bounded
  by `relationship_limit` (default 20, `dbig_requester.config`), and through no
  other route (verified: no `@app` route mentioning relationships in any
  `api.py`).
- `RELATIONSHIP_KINDS = {"DECLARES_FK", "REFERENCE_CANDIDATE"}` —
  `JOINS_OBSERVED` edges are indexed neither as relationships nor anywhere else
  today.
- Containment detail today stops at `basis/estimate/lower/upper`:
  `dbig_builder.builder::_overlap` emits many more metrics on the Evidence
  record (`contained_fraction, shared_tokens, child_distinct_sampled,
  parent_distinct_sampled, jaccard, child_sample_count, parent_sample_count,
  child_sample_method, parent_sample_method, lower_bound_only, ...`) that are
  in `evidence.jsonl` in every snapshot but dropped by the index merge.

## Design

`GET /v1/catalogue/relationships` (scope `search`), query params:

- `source_id` (repeatable) / `source_ids=csv`: edges whose `from_source` or
  `to_source` matches (same-source edges match once).
- `status` (repeatable, real `Edge.status` values), `evidence_tier`
  (repeatable), `kind` (repeatable). Default `kind` =
  `DECLARES_FK,REFERENCE_CANDIDATE,JOINS_OBSERVED`; default excludes
  `status=rejected` (their "never rejected" default).
- `limit` (default 50, 1..500) + `offset`, echoing `search` style; response:
  `{ir_version, snapshot_digest, completeness, as_of, total, relationships: [...]}`.
  `total` is a `COUNT(*)` under the same filters — this is what the ER team
  diffs against the `relationships` table for their A1.
- Body verbatim from the stored JSON, plus (new in the index merge):
  `direction: "child_to_parent"` semantics documented at the response level
  (`from` is the FK-holding/child side for `DECLARES_FK` and
  `REFERENCE_CANDIDATE` — the builder writes `from_id`=child, see
  `dbig_builder.builder` candidate and `DECLARES_FK` construction), `columns`
  pairs remain `[child, parent]` ordered, and the containment block widens to
  the full metric set above (rename-free: ship the evidence metric names).
  `as_of` rides from the snapshot manifest (p3).

Index changes (`search.py::index_snapshot`):

1. Widen `RELATIONSHIP_KINDS` to include `JOINS_OBSERVED` (status `observed`,
   never joinable-overclaiming: the planner allow-list is untouched).
2. Widen the containment merge to copy every scalar metric from the cited
   `value_containment` evidence (skip dict-shaped ones).
3. Bump `INDEX_VERSION`; old indexes answer `STALE_INDEX` exactly as today.

Route changes: `dbig_requester.api` adds the route + `ROUTE_SCOPES` entry
(`/v1/catalogue/relationships` → `search`); query function in `search.py`
reusing the `relationships` table (`json_extract` on the body for the
kind/tier/source filters; a status column already exists for ranking — filter
on it directly).

## Steps (TDD order, L3 first)

1. Failing service test: route 401 without key, 200 with `search` scope, 403
   with a key lacking it (`tests/test_service_security.py` pattern +
   `tests/catalogue_fixes` service tests).
2. Failing data test: build a two-source fixture snapshot (declared FK,
   candidate with containment, observed join, one rejected edge); assert the
   route returns every non-rejected edge of the default kinds with `total`
   equal to the `relationships` table count minus rejected (their A1 diff),
   columns ordered child-first, containment block present with the sample
   counts.
3. Implement index widening + route; regenerate `docs/API.md`.

## Docs (J13) and acceptance

- API.md regenerates (response model declared — see p5's response_model step).
- USER_MANUAL.md: one section "List relationships" with the curl and the
  child/parent convention; DEPLOY.md: note the automatic reindex after deploy
  (INDEX_VERSION bump).
- Acceptance = ER team A1 verbatim: field list identical in shape to the
  question route's `relationships` entries; `snapshot_digest`/`completeness`/
  `as_of` carry the snapshot the rows came from; STALE_INDEX semantics as is.

Effort: M (index + route + response model + docs). Risks: none to inference;
`JOINS_OBSERVED` inclusion is display-only — planner untouched.
