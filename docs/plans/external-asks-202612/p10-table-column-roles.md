# p10 — table-role proposals and the entity/name-column lead

Asks covered: msg#1 #4 (expose table-role annotations: entity/weak-part/
junction/reference + basis), msg#3 item 3 (lookup vs fact vs junction vs
bridge — "does not exist in your code today; verified by exhaustive grep" —
correct, re-verified), msg#5 ask 5 (`{object_id, proposal, name_column, basis,
status:"tentative", confidence:null}`, their A5). Status today: **absent
(exhaustive re-search: only LLM chat roles and `bridge_paths` path vocabulary
hit).** All inputs the message claims we have — verified: uniqueness,
null_fraction, FK fan-in/fan-out, declared keys, field types are in
`builder.assemble`'s hands today.

## Design (one taxonomy, not three)

Single enum, computed once in the builder (F2), shipped as proposals:
`{entity, fact, lookup, junction, weak_part}` with rules that cite their
inputs (their acceptance bar: value + basis + status, never a bare label;
"bridge" from msg#3 is `junction` with two distinct parents — noted in the
rule, not a sixth label; "reference" from msg#1/msg#3 is `lookup`).

Rules (thresholds in builder config, listed in TECH Impl; every fired rule
goes into `role_basis`; priority order resolves conflicts, losers reported in
`role_basis` too as `considered:<label>`):

- `weak_part`: declared PK is composite and contains (at least) one FK
  component — the textbook weak-entity signature; basis
  `declared_pk_over_fk`.
- `junction`: ≥2 outbound single-object FK refs to distinct parents AND ≥80%
  of columns are key-or-FK components (payload-scarcity from profiles/
  constraints); strongest when the PK is exactly the FK components.
- `lookup`: has a declared-or-measured-unique key (existing
  `MEASURED_UNIQUE=0.99` pool), inbound FK degree ≥1, and ≤ `max_lookup_
  payload_columns` non-key columns whose types are text/int/enum-ish.
- `entity`: declared unique key + inbound FK degree ≥1 + at least one text
  payload column (the name carrier) — the ER team's `candidate_entity_table`.
- `fact`: ≥1 outbound FK, inbound FK degree 0, and a majority of non-key
  columns numeric/date/text payload (the mirror of lookup).
- No rule fires confidently ⇒ **no role field at all** (absence is not a
  label; their A5 "returns zero rows rather than guessing").
- `name_column` proposal only for `entity`: a text-family non-key field with
  low `null_fraction`, uniqueness in (0.2, 1) — names repeat, uniqueness=1
  says otherwise — and a basis naming `name_words` (column name is the table
  stem, or name/title/label) plus the measured inputs. `basis` is a list of
  rule tokens only — the messages' `declared_pk | uniqueness_measured |
  name_words | fk_degree` map exactly onto our rule ids.

Honesty contract (their words, adopted verbatim into the model docstring):
`status: "tentative"`, `confidence: null` — never promoted by the reviewer
model (add to the reviewer's no-authority list), only a human decision (p12)
can change any of it.

## Representation and flow

- First-class optional fields on the contracts `Object` model:
  `role: Literal[...] | None`, `role_basis: list[str]`, `role_status`,
  `name_column: str | None` (field id) — declared, not extras (the edge
  `field_pairs` lesson from msg#5: undeclared extras are silent integration
  bugs). Schema re-export.
- Builder computes before `write_artifact` and `model_copy`s the Object rows.
- Search: `entries` gains a `role` column + `role` filter param
  (`INDEX_VERSION` bump); object-kind rows carry the role fields. No separate
  `/v1/catalogue/objects` endpoint (decision recorded: msg#1 accepted either;
  search rows + the p6 fields route cover both readers; an endpoint would be
  the second way to do one thing, F5).
- render: a role badge (labelled "proposed") on object headers.

## Steps

1. Failing builder rule tests per rule (fixtures: classic junction incl.
   composite-FK PK; their `relation_ship_type` lookup vs `relation_ship` fact
   incident pinned as a regression pair — lookup must win on the type table);
   name_column test incl. "uniqueness=1 is NOT a name column"; zero-signal
   fixture asserts role absent.
2. Contract fields + export; model reviewer prompt line (no authority).
3. Index column + filter + response model (rides p5's typed responses).
4. Docs: TECH Impl new §(role rules + why each rule); USER_MANUAL filter
   example (`role=entity`); the proposal-not-fact wording in USER_MANUAL next
   to the role paragraph.

Effort: M. Risk: rule thresholds are judgment — they are config, cited in
`role_basis`, and every one carries a fixture; the ER team's free precision
harness (their msg#2 incentive — per-pair ground truth returned as true/false
stats) is the calibration path for these proposals too; note: that harness
only opens once p16 catalogues their sources.
