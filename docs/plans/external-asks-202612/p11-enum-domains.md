# p11 — enum and CHECK-domain allowed-value sets on field records

Ask covered: msg#3 item 4 (booleans mapped onto enum-typed destination columns
because the labels were invisible). Owner decision D1: **accept** — labels are
schema metadata; ADR + THREAT_MODEL note required; cap the set size.
Status today: **absent end to end — collectors do not even read CHECK
constraints.**

## Current state (verified at 30a750a)

- PostgreSQL constraint collection filters `contype IN ('p','u','f')`
  (`dbig_collectors.runtime` constraint query): CHECK (`'c'`) is never read.
  No `pg_enum` / `pg_type` lookup exists (grep zero hits).
- `dbig_contracts.models::Constraint.kind` is
  `primary|unique|foreign|index` — no `check`, no room for a value set.
- THREAT_MODEL T7 draws the line at *observed* values ("Samples contribute
  type unions, presence flags and bounded counts, never values"); DDL-declared
  labels are a different category the model never addressed — which is why
  D1 mandates the note.

## Design

- **Collect (PostgreSQL):**
  1. enum types: join `pg_attribute.atttypid` → `pg_type` → `pg_enum`, labels
     in `enumsortorder`, attached per column.
  2. CHECK constraints: `contype='c'`, definition via
     `pg_get_constraintdef`; admit ONLY the mechanically simple single-column
     shape `CHECK (col IN ('a','b',...))` (quoted literals; parse with a
     tight regex, no expression evaluator — anything else is stored as a
     `check` Constraint with no labels, honesty by absence).
- **Collect (ClickHouse):** `Enum8/Enum16` labels are already in the type text
  the collector reads — parse them out (`LowCardinality(...)` wrapper looked
  through, like the existing family rules). MongoDB `$jsonSchema` enum
  validators: follow-up entry in the ledger, not this phase.
- **Model:** `Constraint.kind` += `"check"`; new optional fields
  `allowed_values: list[str] | None` (order-preserving for enums),
  `allowed_values_digest: str | None` (sha256 over the sorted, length-prefixed
  labels), `allowed_values_count: int | None`. Cap: config
  `max_allowed_values` (default 100); over the cap ship digest+count only
  (their message accepted "the set (or its digest)"). Labels pass through the
  existing comment cleaning/capping (`DESCRIPTION_MAX_LENGTH` discipline).
- **Flow:** constraints already ride bundle → snapshot nodes? — verify:
  constraints live in the bundle `constraints.jsonl`; the snapshot's
  `nodes.jsonl` union is `Source|Object|Field`, constraints are consumed by
  the builder — so for HTTP exposure the requester index stores check
  constraints with labels; the p6 fields route returns them
  (`allowed_values` beside the profile object), and search field rows gain a
  cheap `has_allowed_values: bool` flag only (no labels in search payloads —
  labels reach callers through the fields route, keeping blast radius small).
- **Security posture (the ADR's core, D1):** labels are schema-declared, ship
  to any caller holding `search` scope, alongside comments that often leak
  more already; THREAT_MODEL T7 gains the explicit ruling + the size cap + a
  note that an enum name itself can be sensitive (the `search` scope's trust
  level is the mitigation; caller keys are per-service by design). ADR file
  `docs/adr/` in the same commit as the collector change (F4).

## Steps

1. Failing live tests (`test_live_tls.py`/`test_live_shapes.py` family): a
   fixture with an `ORDER_STATUS` enum, a simple IN-list CHECK, a compound
   CHECK (`x IN (...) AND y > 0` → labels absent, kind present), a 200-label
   enum (digest only, count right); ClickHouse `Enum8('a'=1,'b'=2)` parsed;
   labels survive into bundle → snapshot constraint rows → fields route body.
2. Contracts: kind + fields + export; collector PG + CH.
3. Requester index + p6-route integration + `has_allowed_values` row flag
   (`INDEX_VERSION` bump — batch with p6's if waves merge in order).
4. Docs: ADR (decision D1 verbatim + the sensitivity analysis), THREAT_MODEL
   T7 amendment, TECH Impl §7 collection, USER_MANUAL fields-route example
   showing labels; API.md regen.

Effort: S–M (PG two queries + one parser; CH is string work). Risk: CHECK
parsing over-reach is the classic trap — the tight-regex-only rule and the
compound-CHECK fixture are the guard.
