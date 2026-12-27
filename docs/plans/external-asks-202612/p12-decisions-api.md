# p12 — decisions over HTTP: `POST/GET /v1/builder/decisions` (promote/reject without shell)

Asks covered: msg#1 #7 (decisions-file over HTTP, same `{child,parent,decision}`
shape + audit), msg#2 G-3 (one decision stops re-proposing in both systems),
msg#4 strong 8 first half ("a way to confirm or reject edges").
Status today: **file-based only, operator-shell-only, and already
cross-rebuild-persistent.**

## Current state (verified at 30a750a)

- `dbig_builder.config::BuilderConfig.decisions_file` → JSON list of
  `{child, parent, decision: confirmed|rejected}` keyed by qualified names
  `<source>.<ns>.<table>.<column>` (`Decision` model); size-capped.
- Applied in `assemble` after all candidates exist (`builder.py`, the
  `candidate_keys` block): `confirmed` ⇒ `evidence_tier="verified"`, `rejected`
  ⇒ `status="rejected"`; ambiguous qualified names applied to neither and
  counted as `unmatched_decisions` on the run record. Because it re-applies on
  every rebuild, decisions persist; `search.py::_VISIBLE` hides rejected edges
  from answers.
- Builder routes today: only the two `assemble`-scope assembly routes. No HTTP
  decision path exists.

This is the human-decision channel the whole ladder depends on ("model can
never confirm"; humans can, per the owner's own file mechanism) — extending it
to HTTP is a credential matter, not a guarantee change.

## Design

- **Store:** the operator's TOML `decisions_file` stays authoritative and
  untouched; the API writes a second file `<state_dir>/decisions-api.jsonl`,
  **append-only**, one row per decision: `{child, parent, decision,
  decided_by, decided_at, comment?, caller}` (`caller` = the authenticated key
  identity, server-recorded — that is the audit). At load, API rows are merged
  over file rows by `(child,parent)` latest-decided-at-wins; the ambiguity rule
  is unchanged. A size cap like the file's; a rotation/trim is out of scope.
- **Routes (new scope `decisions`, both services-facing? no — builder only):**
  - `POST /v1/builder/decisions` `{items: [{child, parent, decision,
    decided_by, comment?}], idempotency_key}` (cap 200/call): validates each
    qualified name against the *current* snapshot-like grammar (reuse the
    `Decision` model; existence in a snapshot is NOT required — the ER team's
    key comes from their own screen), appends, answers `{accepted,
    duplicates, unmatched_shape: [...]}`. Idempotent per
    `idempotency_key` (a replay returns the first answer — reuse the receipts
    pattern).
  - `GET /v1/builder/decisions?child=&parent=&limit=&offset=` — merged view
    (file + API) with provenance per row, so both systems can diff state.
- **Rebuild linkage:** a posted decision changes nothing until the next
  assemble (documented one-liner + response hint `rebuild_required: true`);
  p13's refresh makes one-call real. We deliberately do NOT auto-rebuild on
  write: rebuild is heavy and operator-scheduled (their G-4 speed complaint is
  about *their* pagination, not this).
- **Authority posture:** who may hold `decisions` is an operator issuance
  choice (per-service key files already exist); USER_MANUAL states plainly:
  `confirmed` via this route has the same force as the owner's file entry —
  that is the point, so the scope is issued like shell access, not read
  access. The reviewer model's prompt gets no change (it never had authority).
- **Edge confirm ≠ status change:** confirm sets `evidence_tier=verified`, not
  `status=declared` — declared stays reserved for constraints the source
  itself declares. Wording goes in USER_MANUAL so consumers do not misread it.

## Steps (TDD order)

1. Failing tests: post a confirm + a reject → rebuild marks the fixture
   candidate verified / status rejected exactly like the file path (same
   assertions reused, input channel swapped — L2); audit row carries the key's
   caller name + server time, not the client's claim; malformed names →
   `unmatched_shape`, never a partial append; idempotency replay; scope 403
   for `search`-only keys; GET merged view orders latest first.
2. Implement: scope in builder `ROUTE_SCOPES`, store module in
   `dbig_builder` (state-adjacent, sqlite receipts already live there — same
   directory, plain JSONL is simpler; choose JSONL, F2 one format), config
   wiring, assemble merge, routes.
3. Docs: USER_MANUAL new section (with the ER-team's promotion flow example),
   API.md regen, DEPLOY note that the API decisions file must survive rebuilds
   (same volume as state).

Effort: S–M. Risk: two sources of truth — the merge rule (API-over-file,
latest-wins, ambiguity-preserved) plus its test is the whole mitigation;
document that an operator TOML edit intentionally overrides by *older*
timestamp never — it wins only if newer, and GET shows both.
