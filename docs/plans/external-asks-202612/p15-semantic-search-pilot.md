# p15 — semantic search pilot (measured, gated, removable)

Ask covered: msg#4 strong 9 ("products and contracts" misses a table whose
free text paraphrases them). Owner decision D4: pilot **now**, as a pilot —
this plan is written so it can be deleted cheaply if the measurement is weak.

## Current state (verified at 30a750a)

- Search is lexical: sqlite FTS over `name|context|description|scope` words,
  prefix terms, bm25 (`search.py::index_snapshot`, `INDEX_VERSION=10`);
  `match=all|any`; comments are collected and indexed (decision 2026-09-30),
  so the failure is paraphrase, not missing text.
- The stack already talks to one private vLLM (requester answers, builder
  reviewer) over the OpenAI-compatible contract with a loopback-only rule and
  a `model_digest` honesty field — the embedder is a second model *on the same
  shape of endpoint*, so config/policy machinery mostly exists.
- Their own incident is pinned in our ledger already (attack_search plural
  cases; DEC-7 notes) — paraphrase failure is the same known family.

## Pilot scope (the smallest thing that answers "does it help?")

- **Index:** embed ONLY `object`/`field` name + comment text (metadata — no
  values, no profiles; the no-values guarantee is untouched), at index time
  when `[search.semantic] embed_base_url/model/model_digest` are configured;
  store vectors in a new `vectors` table in the same sqlite index file (brute
  force cosine is fine at ≤10⁵ entries — say the measured ceiling in the
  docstring). `INDEX_VERSION` bump; absent config ⇒ index behaves exactly as
  today (the pilot must be removable by deleting config, F6).
- **Query:** `match=semantic` (new value; `all|any` untouched) embeds the
  query server-side (question words go to the same private model the questions
  route already sends them to — same trust boundary, THREAT_MODEL line reused)
  and returns cosine-ranked entries. First release = pure mode only; no
  hybrid-blend knobs until a real need (ponytail: the blend is the upgrade
  path, named in a comment with its trigger).
- **Freshness honesty:** every response carries
  `semantic: {model_digest, indexed_at}`; STALE_INDEX covers it; digest change
  forces reindex (a different model means different vectors).
- **Failures:** embedder down at index time ⇒ index continues lexical-only +
  `SEMANTIC_INDEX_SKIPPED` diagnostic (never blocks publication — telemetry
  rule family); at query time ⇒ typed `MODEL_UNAVAILABLE`, no silent degrade to
  lexical (a caller asked for semantic).

## Measurement gate (pilot means pilot)

1. Write ~25 paraphrase queries from real incidents (their two examples, our
   attack-suite word pairs, LIVE_TEST questions) + ~50 control queries lexical
   already passes. Commit as `tests/semantic_bench.json` (data, not truth
   from the code — L2).
2. Report: recall@10 on paraphrases (expect big gain) and recall@10 on
   controls (must not regress — pure mode can't touch controls by design;
   the test proves it), latency p95 with the local vLLM, index-time cost.
3. Graduate (keep + document in USER_MANUAL) or delete (revert the commits,
   note the measured result in docs/LESSONS per M14/J14). The report goes to
   the owner before any graduation.

## Steps

1. Contract/config first (model digest required — no digest, no semantic
   mode), failing tests for removable-by-config and no-silent-degrade.
2. Index writer + `match=semantic` + response fields.
3. Benchmark harness + committed query set + measured report into the ledger.
4. Docs only if graduating (a failed pilot ships no user docs, only the
   LESSONS entry).

Effort: S–M. Risks: embedder model choice is a policy point (private vLLM
only, no cloud fallback — enforced by the existing `private_base_url`
loopback/plain-LAN rule); index bloat (vectors are ~KB each — fine); the real
cost is the temptation to graduate it on vibes, which is what the gate is for.
