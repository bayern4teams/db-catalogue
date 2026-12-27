# p9 — `POLYMORPHIC_CANDIDATE`: a machine-readable "not a FK, a discriminator decides" marker

Asks covered: msg#1 #2 (their worst incident: a name heuristic invented
`company.industry_id → industry` where the truth is polymorphic with dangling
values), msg#2 G-2 (confirm feasibility + shape). Status today: **absent; the
builder sees sibling columns but nothing reads them that way.**

## Feasibility answer to them (verdict first)

Yes — minor. `dbig_builder.builder::assemble` already holds
`by_object_name[object_id]` (every field of every object by name), so
`subject_id` + `subject_type` in one table is visible at build time today.
What cannot ship: the discriminator's *values* (which `subject_type` value
selects which parent) — row values are banned from snapshots by a guarantee
they themselves praised. The marker is structural: "this id column sits next to
a discriminator; treat any single-parent link as suspect".

## Design

1. **New edge kind** `POLYMORPHIC_CANDIDATE` (extend the `Edge.kind` literal +
   re-export `edge.schema.json`). Shape: `from_id` = the id column's field id,
   `to_id` = **the discriminator column's field id** (same object — the edge is
   intra-object and says exactly that), `status="tentative"`,
   `evidence_tier="plausible"`, evidence `kind="polymorphic_pattern"` with
   explanation naming both columns and the rule that fired; limitations
   includes `"not_a_foreign_key"` and `"values_partition_unknown"`.
2. **Recognition rule** (after the suffix/key_name candidate loop, so it sees
   every child column considered): a child column matching the reference
   suffix rules whose stem has a sibling column named `<stem>_type`,
   `<stem>_kind`, `<stem>_category` or `<stem>_class` in the same object
   (case-boundary split reused from the existing camelCase rule). Sibling
   must be a text-family column (the discriminator carrier). Emit the marker.
3. **Do not suppress the name-based candidate — annotate it.** If the same
   child column also produced a `REFERENCE_CANDIDATE`, that edge gains
   `limitations += ["discriminator_sibling_present"]` and its tier can never
   rise above `plausible` (a discriminator's presence contradicts a single
   target; deleting the rival edge would be us making the judgment call they
   reserve for humans). Consumers that read `limitations` (their ladder,
   `render`, the reviewer prompt) see the contradiction; the reviewer model is
   told in the prompt contract that this limitation caps the suggestion.
4. **Allow-lists decide joinability — all three stay closed:** the new kind is
   NOT added to `dbig_requester.search::RELATIONSHIP_KINDS`, the planner graph
   edge set, or the planner's joinable kinds (verified allow-lists: unknown
   kinds are excluded automatically — pin that with a test, don't rely on it).
   The p1 route lists it only when `kind=POLYMORPHIC_CANDIDATE` is asked for
   explicitly (default kind set unchanged), with `evidence` text "not a FK —
   human decides", their exact rendering intent.
5. **render.py:** markers show as a distinct badge "polymorphic (not a FK)".

## Steps (TDD order)

1. Failing builder tests: `subject_id` + `subject_type` fixture emits the
   marker with both columns named; a co-produced `REFERENCE_CANDIDATE` carries
   the limitation and capped tier; a plain `company_id` with no sibling emits
   no marker; **regression fixture of their incident**: `industry_id` +
   `industry_type` with a matching `industry` table present → candidate exists
   but is limitation-flagged + marker exists (their three failed runs become a
   pinned case, L6 style).
2. Contract: kind literal + schema export; failing test that planner
   `find_paths` and requester `RELATIONSHIP_KINDS` never traverse/select the
   new kind even when present in the snapshot.
3. Builder rule + reviewer prompt line + render badge.
4. Docs: TECH Impl §8b rules (new rule number, why: the named incident —
   J9), API.md regen, USER_MANUAL one-liner.

Effort: S–M. Risk: false markers when a schema genuinely has a redundant type
column beside a real FK — acceptable: the marker never deletes evidence, and
its own status is `tentative`. Open question worth their input (put it in the
p16 reply): do they also want markers for `<stem>_type` columns whose stem
matches NO id column (the reverse direction)? We ship the id-first rule only
until they answer.
