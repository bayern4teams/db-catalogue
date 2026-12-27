# p3 — freshness: `as_of` on responses, `partial` coverage, live scan receipts

Asks covered: msg#1 #5c (staleness without filesystem access), msg#5 ask 2
(`as_of` in search + receipts, their A2), msg#4 weak 10a (receipt stuck at
`queued`), msg#4 strong 8 second half ("say what `partial` covers").
Status today: **as_of never leaves the disk; the requester receipt is frozen.**

## Current state (verified at 30a750a)

- `Manifest` (models) carries `as_of` (required, UTC) and `completeness`;
  `write_artifact` sets `as_of = created_at = now` at assembly time; per-source
  scan time is `run.observed_at = bundle manifest.as_of` (builder).
- Responses carry `snapshot_digest` + `completeness` (`search`, questions,
  `find_paths` envelope) — **no response carries `as_of`** (grep: `as_of`
  appears only in artifact code, the HTML render page, and builder).
- `search.py::index_snapshot` keeps an `index meta` row (`snapshot`,
  `snapshot_digest`, `completeness`, `index_version`) — the natural place to
  also keep `as_of` and `partial_reasons`.
- `partial_reasons` are written on the builder run record only when partial
  (`SOURCE_BUNDLE_PARTIAL <source>`, `FOREIGN_KEY_TARGET_OUTSIDE_SNAPSHOT`,
  `MODEL_REVIEW_FAILED`, `PREVIOUS_COMPLETE_BUNDLE_USED <source>`) and shown on
  the HTML page — not in any API response. (Answer to "what does partial
  cover": exactly those reasons.)
- Receipts: `dbig_requester.scan::dispatch_scan` stores one receipt
  (`submitted` for the bundle adapter, the collector's `queued` for the http
  adapter) into `scan-receipts.sqlite3`; `scan_status` re-reads that row and
  nothing ever updates it. DEPLOY.md step 9.2 tells operators to poll the
  collector directly (`:8441/v1/collector/scan-requests/<id>`) — a documented
  workaround for this defect. The collector's own queue does track
  `queued→running→complete/failed` with `bundle_path` and `error`.

## Design

1. **`as_of` + `partial_reasons` in the index meta and responses.**
   `index_snapshot` stores the manifest's `as_of` and (when present) the run
   records' `partial_reasons` union; `GET|POST /v1/catalogue/search`, the
   questions response and `POST /v1/catalogue/reindex` echo
   `as_of` next to `snapshot_digest`/`completeness`, and `partial_reasons`
   when `completeness == "partial"`. `find_paths` envelope: same, sourced from
   the planner graph's stored snapshot meta. Their A2 (as_of equals the
   volume-side manifest for the same digest) becomes a checkable claim — our
   test asserts exactly that equality against the written artifact.
2. **Live receipts.** `scan_status` in the requester: when the stored receipt
   is non-terminal and a collector HTTP route is configured
   (`ScanConfig.collector_url` + `http_token_env` — the pair
   `dispatch_scan` already uses), fetch `GET /v1/collector/scan-requests/{id}`,
   and if newer, `INSERT OR REPLACE` and return it. A collector that is down
   degrades to the stored receipt (never an error): their polling loop can
   always run. When the fetched receipt is `complete`, the requester adds
   `scopes` (from its own stored request) — `observed_at` is added where the
   truth lives: extend `ScanReceipt` (contracts `scan.py`) with optional
   `observed_at` (the finished bundle's manifest `as_of`, read by the
   collector's `process_next` when it writes the row) and optional
   `completeness`. Additive optional fields on an unsigned model: no signature
   impact (unlike p7's signed request).
3. **Docs.** DEPLOY.md step 9.2 loses the workaround sentence once this
   lands; USER_MANUAL gains "How old is my answer" (digest + as_of + STALE_INDEX
   semantics) and "`partial` means exactly these reasons".

## Steps

1. Failing tests: (a) search response `as_of == manifest.as_of` of the indexed
   snapshot (read the artifact in-test — independence per L2); (b) with a
   stand-in collector, a `queued` receipt flips to `complete` after one GET and
   carries `observed_at`; a dead collector keeps `queued` (no error); (c)
   `partial_reasons` appear iff partial.
2. Implement; extend the `ScanReceipt` contract model + schema export
   (`scripts/export_schemas.py`); bump nothing in `INDEX_VERSION` unless a new
   meta column is added — it is, so bump once (shared with p1's bump if the
   waves merge in order).
3. Docs same commit (J13).

Effort: M. Risk: requester→collector call inside a GET adds an outbound
dependency — bounded by the existing http adapter's timeout config, degraded
silently, and covered by the dead-collector test.
