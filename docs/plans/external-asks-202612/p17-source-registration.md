# p17 — self-service source onboarding: one human authorization, everything after automatic

Owner decision D9 (2026-12-27, verbatim): "we should completely be general not
specific per database... we should modify some endpoint to handle these
issue." Owner follow-up (verbatim): "as this is service we should make it more
indepndent as possible... for example enrich team want its app to use this
services then first human make enrich app authorized to db-catalogue then
everything else should be automatic... could it possible? deep research"
Research answer: **yes.** This supersedes `p16`'s per-database TOML drafts as
the onboarding path, and amends the USER_MANUAL line "no key page, no
self-service" (docs/USER_MANUAL.md:239): keys stay human-issued (that single
human step IS the authorization the owner described), but sources become
fully self-service over HTTP afterwards. Status today: **absent; the enablers
are verified to already exist.**

## Enabling facts (verified at current HEAD + compose + ADR)

1. Login JSON is read PER SCAN, never cached at startup
   (`dbig_collectors.runtime::connection_settings` runtime.py:2160-2170, called
   by `_collect` runtime.py:2174) — a credential that appears between two scans
   is used by the next one with no restart.
2. The collector already has a WRITABLE volume (`collector-state
   -> /var/lib/dbig/state`, compose.yaml) with the rest of its filesystem
   `read_only` and `user: 10001:10001` — a credential store the service writes
   itself is possible, files land 0600 owned by the service user, and that
   volume is mounted on NO other container.
3. The requester already authenticates TO the collector with its own key
   (`DBIG_COLLECTOR_TOKEN_FILE=/run/secrets/requester_collector_token`;
   collector `route_scopes={"/v1/collector/": "scan"}`, api.py:22) — the
   service-to-service hop for a provisioning call exists and follows the
   pattern.
4. Transport posture is an owned, accepted decision: plain HTTP on the LAN
   (ADR-001 decision 14) and plain database connections (decision 20), each
   with the C5 note (owner approval 2026-11-21/22, review 2027-05-21). A
   one-time password POST under that posture is consistent, not new policy;
   the requester→collector hop rides the compose-internal `dbig` network.
5. The ONLY gates are the two startup snapshots (requester
   `ScanConfig::sources_from_file`; collector `load_sources` once in cli
   serve) and one choke point for refusals (`UNKNOWN_SOURCE` at
   `accept_scan`, scan.py:165). Builder/planner need no source knowledge at
   all (self-populate from signed bundles; `source_state` verified).
6. Caller keys load ONCE at app build (`service_keys` called in
   `create_app`, collectors api.py:21 — same in every service's
   `create_app`) → today, authorizing a new team means editing a key file and
   restarting. This workstream fixes that too (hot reload, below), because
   the owner's model says the human step must not need container surgery.

## Target flow (the owner's model, made concrete)

1. **Human step (once per team, ever):** operator adds the team's caller key
   hash to the service key files with scopes (`sources`, `scan`, plus the
   read scopes the team needs — the `enrichment-engine` live key is the
   template). With the hot-reload change this takes effect on the next
   request, no restart. Revocation is the same edit.
2. **Team registers a database itself:** `POST /v1/sources`
   {source_id, kind, host, port, database, user, password, namespaces, tls}.
   Requester validates (source_id grammar + collision, private-network host
   via `security::private_address`, `tls=false` only for loopback, namespace
   grammar), forwards to the collector over
   `POST /v1/collector/source-provision` (new scope `provision`, accepted
   only from the requester's own key). Collector: TESTS the connection under
   the login (typed failure ⇒ `SOURCE_LOGIN_REJECTED` with the reason, the
   password is not kept on failure), then stores the login JSON in its own
   volume (`/var/lib/dbig/state/logins/<source_id>.json`, 0600, never
   mounted elsewhere, never logged, never bundled) and writes the registry
   row. Response: `{status: "active", source_id}` — or the typed error.
3. **Team scans/reads with the existing routes** (scan → poll → reindex, or
   `p13`'s one-call refresh once it ships). Registry-active sources behave
   exactly like TOML sources from here; p3 receipts and p13 inherit.
4. **`DELETE /v1/sources/{id}`** → registry `disabled` + collector deletes the
   stored login. Bundles/edges keep the source identity (audit; never
   row-delete).
5. `GET /v1/sources` lists the registry with status + `last_error` — state
   with provenance, never a bare label.

**Security diff from today, stated plainly:** the password now travels twice
— team→requester (LAN HTTP, the accepted ADR-001 posture with its review
date) and requester→collector (compose-internal network) — and is stored on
the collector's own volume instead of `./secrets/sources/` in the host deploy
directory (strictly narrower exposure: one container can read it; today every
process on the host can). Registry rows hold NO secret: identity, host,
namespaces, status, the store path. Nothing enters bundles or snapshots.
Registration still grants no data access: scans remain policy-gated.
Per-team ownership: the registering caller name is recorded; a caller may
dispatch scans only for sources it registered or that list it
(`requester_ids`). Open transport sub-question (asked same day, F-a): accept
the plain-LAN posture for the credential-carrying route (recommended — it is
the already-ruled posture), or make just that route refuse plaintext unless a
future TLS/cert step lands.

## Design

- **Registry:** sqlite in a new `source-registry` named volume (rw on the
  requester, ro on the collector; WAL on a shared mount is the same-inode
  pattern every sqlite store here already uses). Requester is the only
  writer; the collector reads it per request (precedent: WAL sqlite
  everywhere). Registry written by the requester AFTER collector provisioning
  succeeds, so a registry row always means a provisioned, connectable source.
- **Two-layer lookup replaces two startup snapshots:** requester dispatch and
  collector `accept_scan`/`process_next` accept TOML ∪ registry-active
  (collision at registration ⇒ 409, file wins — operator override preserved);
  collector builds `SourceConfig` on the fly (login `connection_file` = the
  store path; signing key and budgets from `[defaults]`, SERVICE_FIELDS
  equality intact since HTTP settings stay global). Startup "refuse to boot
  with zero sources" relaxes to "zero in file AND registry unreachable".
- **Key hot reload:** `ServiceGuard` reloads its key file when mtime changes
  (per-request stat, reload on change) — contracts-level change, F2, covers
  all five services; a removed key stops working on the next request.
  Documented as the trade that makes authorization a file edit, not a
  restart.
- **`dbig_contracts`:** new scope names `sources` (requester) and
  `provision` (collector, internal); registration/provision wire models
  (password field write-only in docs/OpenAPI so it never renders in a
  response or the spec).

## Steps (TDD order, one wave per owner D10)

1. Failing tests: full happy path register→active→scan→search on a fixture
   DB with NO TOML entry and NO restart (this is the proof of the owner's
   model); password-bearing 400/409/typed-rejection paths; provision refused
   without the requester's key; registry never contains the password (grep
   the file in the test); disabled source refuses scans but old bundles still
   assemble; key hot reload: add hash mid-test, next call passes, remove,
   next call 401; per-team dispatch gating.
2. Contracts: wire models + scopes + guard reload.
3. Requester: `/v1/sources*` routes + registry + validation + forward.
4. Collector: `/v1/collector/source-provision` + login store + per-request
   source resolution + `UNKNOWN_SOURCE` unchanged.
5. Compose: `source-registry` volume; DEPLOY step 5 rewritten (TOML =
   bootstrap/operator floor); registry + login-store lines added to the
   DEPLOY backup note (the login store is as unrecoverable as secrets — say
   so); B10 holds: compose/DEPLOY are the committed files.
6. Docs (J13/J6): USER_MANUAL:239 amended; THREAT_MODEL credential-flow
   paragraph (the security diff above, verbatim, with the F-a outcome);
   ARCHITECTURE data contract gains the registry + login store; API.md
   regen; ADR-001 gains a dated amendment line if F-a lands as
   accept-plain.

Effort: M–L (it was M as file-drop; the automation adds the store,
provisioning hop, and guard reload). Risks: registry WAL across two
containers (one writer — the documented safe pattern); credential store
backup (DEPLOY line + same handling as secrets today); drift TOML/registry
(collision rule kills it).

## Decisions recorded

- D10 (owner, 2026-12-27): everything lands in ONE wave —
  "everything should fix and implement in one wave" — on one implementation
  branch after the plans merge to main; ordering inside the wave stays:
  contracts → collector → requester/planner/builder → deploy → docs, gates
  (golden regen, p7 replay gate, compatibility tests) per workstream still
  apply.
- F-a CLOSED (owner D12, 2026-12-27, verbatim "i accept option A"): the
  credential POST rides the accepted plain-LAN posture (ADR-001 decisions
  14/20, review 2027-05-21); THREAT_MODEL paragraph + ADR-001 amendment ship
  with this workstream. The owner's follow-up (setup UI, `p18`) builds on the
  routes created here.
