# p18 — setup UI page (browser front-end for onboarding + operations)

Owner decision D13 (2026-12-27, verbatim): "i accept option A and also in
addition i want you to implement simple setup UI page. do you understand? full
detail setup page" — plain-HTTP registration accepted (D12/F-a closed), and a
setup page becomes part of the wave. Interpretation (state before build): a
single web page at the requester where a team's human (and the operator) can
do the WHOLE setup flow visually — validate their key, register a database
(including the password, once), trigger scans, watch status and freshness —
because "everything automatic" is only automatic once you remove curl. Status
today: absent; every capability it needs is created by p17 + p3; precedent for
a keyless served page exists (ADR-001 decision 22: `/docs`, `/redoc`,
`/openapi.json` answer without a key, JS vendored in the wheel, never a CDN).

## Design

Served at `GET /setup` by the requester, same route family and CSP discipline
as `docs_pages.py`: one self-contained HTML+JS file inside the wheel
(`dbig_requester/static/setup.html`), zero external fetches, keyless to LOAD
(it is a form, not data), every DATA call it makes carries the bearer key.
No build tooling, no framework (ponytail: plain JS + fetch).

Sections, top to bottom:

1. **Connection.** Caller-key input (kept in `sessionStorage` only — gone when
   the tab closes; never localStorage), validate button → calls
   `GET /v1/catalogue/search?limit=1`; shows the caller's effective scopes on
   403/401 typed errors so "my key doesn't work" is self-diagnosing.
2. **My sources** (needs scope `sources`, p17). `GET /v1/sources` table: id,
   kind, status (`pending_login|active|disabled`), `last_error` verbatim —
   state with provenance, the same honesty rule as everywhere.
3. **Register a database** — the form mirroring p17's `POST /v1/sources`:
   source_id, kind (postgresql|clickhouse|mongodb), host, port, database,
   user, **password** (write-once input: cleared on submit, never re-rendered,
   never stored client-side), namespaces (comma list), tls checkbox (the form
   shows the loopback rule the server enforces, so the error never surprises).
   Client-side checks are a MIRROR of server rules, never a replacement. Result:
   typed code inline (`SOURCE_LOGIN_REJECTED` shows the collector's reason),
   retry in place.
4. **Scan & refresh.** Per-source [Scan] = existing signed-request path is
   operator-triggered today — the UI shows scan receipts + status live
   (`GET /v1/scan-requests/{id}` with p3's live-following semantics) and a
   [Refresh] button once p13's one-call route exists.
5. **Freshness panel.** `snapshot_digest`, `as_of`, `completeness`,
   `partial_reasons` (p3 fields) — answers "how old is what I just read?"
   without the filesystem, visible to every logged-in caller.
6. **Operator view** (rendered only when the key's scopes allow; server
   enforces, the UI just decorates): all sources across teams, disable
   (`DELETE /v1/sources/{id}`), and the five services' `/healthz` + version
   header (p4).

**Non-goals, stated so nobody builds them by accident:** no key issuance, no
key display, no key rotation in the UI (keys stay human-file-issued — the one
human step the owner's model keeps); no SQL console, no data preview (values
never leave the collector — unchanged guarantee); no account management on
customer databases (they bring their own read-only account, p16 spec).

## Steps (TDD order, inside the single wave, AFTER p17+p3 routes exist)

1. Route tests first: `GET /setup` serves keyless with CSP headers; asset
   contains no external URLs (test greps the shipped HTML for `http(s)://`
   src/href beyond same-origin); the page's fetch calls exactly match
   OpenAPI-listed routes (a test that walks the JS route strings against the
   exported spec — the UI can no longer drift from the API silently).
2. Static asset + route + docs_pages-style wiring in requester.
3. Sections 1-2-3 against the p17 routes (requester test client); 4 against
   p3 receipts; 5 against p3 fields; 6 gated on scopes.
4. Docs (J13): USER_MANUAL gets the page as the recommended path (the curl
   ceremony stays as the reference); README feature list one line; API.md
   regen; THREAT_MODEL one line: page is static and keyless like /docs; the
   password field's life is one POST (D12 posture).

Effort: S–M on top of p17 (the routes are the hard part; the page is thin).
Risk: UI/API drift — pinned by the spec-walk test above, not by discipline.
