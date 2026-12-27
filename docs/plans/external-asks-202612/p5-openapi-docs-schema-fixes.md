# p5 — OpenAPI truth: security schemes, response models, error codes, scopes; schema/doc fixes

Asks covered: msg#1 #8b (/static undocumented), #8c (API.md claims scopes but
emits none; omits 401/403/409/502/503), msg#1 nice-to-have (scopes matrix),
msg#4 weak 7 (empty response schemas, no security scheme, "/openapi.json needs
a key" — **already fixed** at HEAD by decision 22 / `OPEN_DOC_PATHS`), msg#4
weak 10b (contracts validates only its own record types — undocumented), msg#5
ask 3a (`edge.schema.json` missing `field_pairs`/`numeric_ranges_overlap`),
msg#5 ask 3b (`evidence_status` examples name enum values that do not exist),
msg#4 strong 6 partial (the timeout "fix" is a docs correction).
Status today: **all claims verified true except the /openapi.json key one.**

## Current state (verified at 30a750a)

- `response_model` on exactly 3 routes (collector ×2, requester questions); no
  `responses={}` dicts anywhere → 401/403/409/413/429/502/503 are invisible to
  OpenAPI and API.md shows "Status codes: 200, 422".
- No `HTTPBearer`/`securitySchemes` anywhere in Python (only inside vendored
  redoc JS). Swagger "Try it out" cannot send auth.
- `scripts/export_api_docs.py` renders summary/params/body/response-when-$ref
  and a Status-codes line; it emits **no scopes** while the generated header
  claims "Scopes per route are listed under each service" (docs/API.md header,
  verified). The real scope table lives only in USER_MANUAL §1.
- Keyless doc paths are `/docs /redoc /openapi.json /static/*`
  (`OPEN_DOC_PATHS`/`OPEN_DOC_PREFIXES` in service.py); `/static` appears only
  in THREAT_MODEL.md, not in API.md/USER_MANUAL/DEPLOY.
- `schemas/ir-v1/edge.schema.json` omits `field_pairs` and
  `numeric_ranges_overlap` (builder emits them via `extra="allow"`; both the
  requester index and render read them).
- `SearchRequest.evidence_status` description says
  "(`proposed`, `confirmed`, ...)"; the real values are the `Edge.status` enum
  (`declared|strong|tentative|rejected|observed`) of edges touching the entry
  (planner lineage adds `executed|defined` in its own graphs — requester-side
  `STATUS_RANK` even ranks `executed`). The generator copies this description
  verbatim, so the phantom enum reaches API.md and the live docs.
- `dbig_contracts.schemas::MODELS` validates catalogue record types only; the
  limitation is implicit (USER_MANUAL "the catalogue's schemas").
- Their msg#4 "the 60-second model timeout is fixed in code" is wrong:
  `timeout_seconds = 60` is deploy config (`deploy/config/requester.toml`,
  `[requester.answer]`); the code default is 20. Docs-only correction:
  USER_MANUAL should show the knob next to the 503 `MODEL_TIMEOUT` error.

## Design (one commit chain, five groups)

1. **Declared auth + scopes in OpenAPI.** Each `create_app` adds an
   `HTTPBearer` securityScheme; every guarded route declares
   `security=[{"Bearer": []}]` and `openapi_extra={"x-dbig-scope": <scope>}`
   taken from the same `ROUTE_SCOPES`/guard source of truth (no second table to
   drift). ServiceGuard behaviour unchanged — the declaration is for docs.
   `export_api_docs.py` renders `Scope: search` per route from
   `x-dbig-scope`, plus a generated scopes matrix per service (msg#1
   nice-to-have), and fixes the header claim to match reality.
2. **Error responses declared centrally.** A shared
   `dbig_contracts.errors.ERROR_RESPONSES` map (401 UNAUTHORIZED, 403
   FORBIDDEN_SCOPE, 404, 409 STALE_INDEX/REPLAY_CONFLICT, 413, 422, 429
   RATE_LIMITED, 502/503 model codes) applied as a `responses=` argument by a
   small helper each route decorator uses; the generator's Status-codes line
   then becomes truthful. A check (K4) asserts every routed path declares the
   guard's codes — extend `tests/test_openapi_all_services.py`.
3. **Response models.** Typed pydantic response models for the routes
   returning bare dicts, ordered by caller value: `/v1/catalogue/search`,
   the new p1/p2/p3 routes (born typed), scan-requests, join-paths/plans
   envelope, builder assembly job. (Requester question already typed.) This
   also makes API.md's response tables fill in.
4. **Doc-truth fixes.** Fix the `evidence_status` description to the real
   enum and say it means "edge status of relationships touching the entry";
   document `/static/*` in the API.md header template + USER_MANUAL + DEPLOY
   step 8; add one USER_MANUAL sentence "the validate route checks catalogue
   record types, not scanned schemas"; USER_MANUAL shows `timeout_seconds`.
5. **Edge schema completeness.** Declare `field_pairs: list[list[str]]` and
   `numeric_ranges_overlap: bool | None` as first-class optional `Edge`
   fields (not extras) in `dbig_contracts.models`, re-export
   `schemas/ir-v1/edge.schema.json` via `scripts/export_schemas.py`. Existing
   snapshots validate unchanged (additive); golden files only change if the
   export formatting changes — check and report.

## Steps

1. Failing tests: every routed path's OpenAPI operation carries a security
   requirement and the right `x-dbig-scope`; every error code in the guard
   table appears in the operation's responses; `edge.schema.json` lists both
   missing properties; the `evidence_status` description contains only real
   enum values (assert against the `Edge.status` literal — L2 independence).
2. Implement groups 1–5; regenerate API.md; run the docs gate locally
   (`markdownlint-cli2`, `lychee`, `vale`, `scripts/mermaid_check.py`).

Effort: M (mostly mechanical, but touches all five services' routes). Risk:
generated API.md diff is large — reviewers should read the scopes matrix, not
the whole file.
