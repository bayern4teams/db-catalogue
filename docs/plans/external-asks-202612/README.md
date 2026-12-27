# External team asks, December 2026 — implementation plans

Five messages reached the db-catalogue team from the merge-engine / ER-service /
enrichment-engine side (three dated 2026-12-17, two undated, all citing repo HEAD
`30a750a`). This folder holds one plan file per workstream. Every ask in the
messages is mapped here to exactly one workstream, and every workstream states
the current code state with `path::symbol` citations checked at `30a750a`.

## Decision log (owner, via chat 2026-12-27)

| # | Question | Owner's words | Plan effect |
| --- | --- | --- | --- |
| D1 | Enum/CHECK allowed-value labels on field records | "Yes — enum labels + CHECK IN-lists are schema; ADR + THREAT_MODEL note; cap set size" | `p11` accepted; ADR and `THREAT_MODEL.md` note are required parts of the change |
| D2 | Hash/random sampling scope | "Hash sampling in collectors + sample size in the ScanRequest contract (signer bump, their full ask #1)" | `p7` includes the signed-contract change |
| D3 | Profile read-through shape | "Full profiles into the snapshot + GET /v1/catalogue/fields/{id}" | `p6` changes the snapshot file set and golden artifacts |
| D4 | Contested features | "Also a semantic search pilot now" (in a choice whose base was "Rate-limit+version headers + batch join-paths now; async questions and semantic search to backlog"). Assumption stated: phase 1 = headers + batch + pilot; async questions stay backlog. Correct us if the assumption is wrong | `p4`, `p2` and `p15` are in scope; `p14` is backlog |
| D5 | Refresh orchestration | "Also build one /v1/builder/refresh endpoint doing all five steps" | `p13` builds the endpoint; the machine-readable sequence doc ships with it |
| D6 | Async questions | "Build it in phase 1 anyway" | `p14` moves from backlog into wave 1 |
| D7 | graft's `.gitignore` edit | "Keep it — commit as a small separate chore" | committed as `ec21212` |
| D8 | merge-engine key grant | "Also decisions + refresh now — they are trusted" | `p16` grant table adds the two scopes at issuance time |
| D9 | Source onboarding generality | "we should completely be general not specific per database... we should modify some endpoint to handle these issue" | `p17` (self-service HTTP source registration) replaces `p16`'s per-database TOML drafts |
| D10 | Waves | "everything should fix and implement in one wave" | ALL workstreams (p1–p19) land in one wave on one implementation branch after the plans merge; internal ordering and per-workstream gates still apply |
| D11 (F-a CLOSED) | Self-service credential flow | "first human make enrich app authorized to db-catalogue then everything else should be automatic... could it possible? deep research" | `p17` answer: yes — one human key issuance per team, then registration WITH credentials over HTTP into a collector-owned store |
| D12 | Credential-route transport | "i accept option A" | the registration POST carries the password once over the plain-LAN posture, covered by ADR-001 decisions 14/20; THREAT_MODEL paragraph + ADR-001 dated amendment ship with p17 |
| D13 | Setup UI | "in addition i want you to implement simple setup UI page... full detail setup page" | new `p18` — one self-contained page at `/setup` on the requester: validate key, register database (password once), trigger scans, see freshness; key issuance stays out (human-file rule) |
| D15-D17 | Speed (owner add-on) | "all of them" (every phase's speed pain is real); "Bounded parallel per source (e.g. 4 workers, configurable)"; "first don't increase resource. we should first improve our algorith and our code not resources" | `p19-speed.md` — algorithm-first tiers, every resource raise parked behind `scripts/scale_benchmark.py` measurements |
| D14 (fact) | Their origins | measured live 2026-12-27, see p16 | already registered AND scanned (stale Nov-25 snapshot, `partial` for MODEL reasons); nothing was created or changed on `<bench-box address>` |

Live facts measured on the app machine (owner: "its username is
the deploy account on the app machine"): `DBIG_ALLOW_PLAIN_LAN=1` SET in the running requester
env; five `dbig-*` containers healthy 5 days on `<app-machine address>`:8441-8445; image
`0.1.1`; deploy dir `<deploy dir on the app machine>`; key files hold
`ops(*)`, `requester(scan)` (collector) and `enrichment-engine` (requester
`search/ask/scan/reindex`, builder `assemble`, planner `plan/graph`, collector
`scan`; expires 2027-06-01) — the exact template for the merge-engine grant;
no `merge-engine` caller exists yet.

D1–D9 are these plans' decisions; the implementation commits must copy them into
`docs/adr/` (D1 explicitly, per AGENTS F4) before or with the code.

## Ask-to-workstream map

| Message ask | Workstream |
| --- | --- |
| msg#1 #1 reservoir sampling | `p7-sampling-option-d.md` |
| msg#1 #2 / msg#2 G-2 polymorphic marker | `p9-polymorphic-candidates.md` |
| msg#1 #3 RI defect report | `p8-ri-defect-report.md` |
| msg#1 #4 / msg#3 item 3 / msg#5 ask 5 table+column roles | `p10-table-column-roles.md` |
| msg#1 #5 reachability, caller key, as_of staleness | `p16-ops-merge-engine-onboarding.md`, `p3-freshness-and-receipts.md` |
| msg#1 #6 / msg#2 prereq cataloguing their origins | `p17-source-registration.md` (mechanism) + `p16-ops-merge-engine-onboarding.md` (their specifics — measured: already registered + scanned, stale) |
| owner add-on: setup UI page (D13) | `p18-setup-ui.md` |
| owner add-on: speed of every phase (D15-D17) | `p19-speed.md` |
| msg#1 #7 / msg#2 G-3 / msg#4 weak 8 decisions over HTTP | `p12-decisions-api.md` |
| msg#1 #8a requester.toml bearer claim | `p4-guard-headers-auth-hardening.md` (verdict: not a bug; hardening + reply) |
| msg#1 #8b /static undocumented, #8c API.md scope/error claims, msg#1 nice-to-haves, msg#4 weak 7 | `p5-openapi-docs-schema-fixes.md` |
| msg#2 G-1 / msg#3 item 2 / msg#4 weak 4 / msg#5 ask 1 per-edge evidence numbers | `p1-relationships-route.md` (+ `p3` for `as_of`) |
| msg#3 item 1 profile read-through | `p6-profiles-in-snapshot.md` |
| msg#3 item 4 enum value sets | `p11-enum-domains.md` |
| msg#4 strong 1 / msg#5 ask 1 relationships listing route | `p1-relationships-route.md` |
| msg#4 strong 2 join columns as fields | `p2-planner-hop-columns-batch.md` |
| msg#4 strong 3 edge direction | `p1-relationships-route.md`, `p2-planner-hop-columns-batch.md` |
| msg#4 strong 5 rate-limit headers + batch | `p4-guard-headers-auth-hardening.md`, `p2-planner-hop-columns-batch.md` |
| msg#4 strong 6 model timeout / async questions | `p14-backlog-async-questions.md` (in wave 1 per D6; timeout "fix" is docs — p5) |
| msg#4 strong 8 confirm/reject + "what partial covers" | `p12`, `p3` (`partial_reasons` exposure + docs) |
| msg#4 strong 9 semantic search | `p15-semantic-search-pilot.md` |
| msg#4 weak 10 scan receipt / contracts-validation scope | `p3-freshness-and-receipts.md`, `p5` |
| msg#5 ask 2 freshness fields | `p3-freshness-and-receipts.md` |
| msg#5 ask 3 edge.schema.json + evidence_status docs | `p5-openapi-docs-schema-fixes.md` |
| msg#5 ask 4 one-call refresh | `p13-refresh-endpoint.md` |

Not planned (deliberate non-asks by the senders, checked): msg#1 "what we do NOT
ask", msg#3 non-asks, msg#5 "what we deliberately do NOT ask". msg#2 G-4 is
theirs. The ER team's acceptance bar (their A1–A5) is reproduced inside the
matching plan files; we accept it as our done-criteria for asks 1, 2 and (if
built) 5.

## Phasing

Owner decision D10 (2026-12-27): one wave — "everything should fix and
implement in one wave" — after these plans merge to main, on a single
implementation branch, tested and verified live. The waves below stay as the
BUILD ORDER inside that branch (and as the revert/blast-radius map):
contracts models/scope first, then collectors, requester/planner/builder,
deploy, docs last. Per-workstream gates are unchanged: golden regeneration
happens once after all snapshot-affecting changes (p6–p11), the p7 replay
gate (owner-true pairs lost = 0) still blocks merge, the ScanRequest
compatibility test still gates p7, and p15's graduation gate still decides
the pilot. The former wave split only separated risk; sequencing inside the
single wave preserves it.

## Cross-cutting impact matrix

| Change | Touches | Note |
| --- | --- | --- |
| Snapshot file set (`p6` profiles, `p8` ri evidence, `p10` role fields, `p11` constraint labels) | `dbig_contracts.artifact::SNAPSHOT_FILES`/`MODELS`, `write_artifact`/`read_artifact`, golden artifacts (`tests/test_golden.py`), `dbig_builder.render` | A snapshot with new files is byte-different; old readers refuse unknown content only if the manifest says so — state `ir_version` handling per change (see each plan) |
| Search index (new route tables, role column, semantic vectors) | `dbig_requester.search::INDEX_VERSION` bump | Bump refuses old indexes with `STALE_INDEX` (`search.py::search`); operators reindex after deploy — put it in DEPLOY.md each time |
| Signed ScanRequest (`p7`) | `dbig_contracts.scan::ScanRequest` (`extra="forbid"`), `sign_scan` canonicalization, `schemas/ir-v1/scan-request.schema.json` | Additive-optional field; a compatibility test (old signature verifies on new code) gates the merge; only a breaking change would force an `IR_VERSION` bump (`dbig_contracts.models::IR_VERSION`) |
| `Edge.kind` / `Edge.status` additions (`p9`) | `dbig_contracts.models::Edge`, `edge.schema.json` export, the three kind-filter sets in `dbig_requester.search::RELATIONSHIP_KINDS`, `dbig_planner.graph`, `dbig_builder.render` | All three filters are allow-lists, so an unknown new kind is excluded from joinable edges automatically — that is the design, not an accident |
| ServiceGuard (`p4`) | `dbig_contracts.service::ServiceGuard` | One change covers all five services (F2) |
| Source registry (`p17`) | new shared sqlite (writable volume, requester-written, collector-reads-ro); two startup allow-lists become two-layer lookups; new scope `sources` | Containers stay `read_only`; registry is unrecoverable state — DEPLOY backup line grows; TOML remains the bootstrap floor (collision ⇒ file wins) |
| docs/API.md | `scripts/export_api_docs.py` | API.md is generated; all doc fixes land in the generator or the route/OpenAPI metadata, never hand-edits |

## Reply obligations

The senders asked direct questions we owe them a written answer to, whatever we
build: the bearer-key claim verdict (`p4`), the timeout-already-configurable
correction, the receipt follow-through (`p3` fixes it), the scope of `partial`
(`p3`), and the account-spec answer for their origins (`p16`). The reply draft
is part of `p16`.
