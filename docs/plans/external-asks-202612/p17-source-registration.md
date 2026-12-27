# p17 — general HTTP source registration (any team, any database, no operator TOML edits)

Owner decision D9 (2026-12-27, verbatim): "we should completely be general not
specific per database... we should modify some endpoint to handle these
issue." This supersedes `p16`'s per-database TOML drafts as the onboarding
path and supersedes the USER_MANUAL policy line "Keys are files on the app
machine: no key page, no self-service" (docs/USER_MANUAL.md:239) for SOURCE
REGISTRATION ONLY — caller keys stay file-issued, and so do database
credentials (see the credential rule below). Status today: **absent; blockers
verified to be exactly two startup-loaded allow-lists.**

## Current state (verified at current HEAD, both research agents + lead re-reads)

- A source today = one `[[source]]` block in `deploy/sources.toml` (git-ignored;
  template `deploy/sources.example.toml`) carrying `source_id`, `kind`,
  `connection_file` or `connection_env` (exactly one — collectors
  config.py `SourceConfig::one_login_reference`), `namespaces`, `tls`; the login
  JSON (host, port, database, user, **plaintext password**) lives in a
  per-source file under `deploy/secrets/sources/`, mounted read-only into the
  collector only (compose.yaml mounts; THREAT_MODEL boundary 1: the collector
  holds the only database credentials).
- The SAME TOML is mounted into the requester (`sources.toml ->`
  `/etc/dbig/sources.toml`, compose) which reads only `source_id+namespaces`
  into `allowed_sources` **at startup** and refuses to boot with zero sources
  (requester config.py `ScanConfig::sources_from_file`). The collector parses
  it **once** in `serve` (collectors/cli.py) — no re-read anywhere, no reload
  mechanism exists (verified: no watcher/SIGHUP in packages/).
- Onboarding today = edit TOML + drop a secrets file + `docker compose up -d
  --force-recreate collectors requester` + the manual 5-step scan pipeline
  (DEPLOY.md:331).
- Everything AFTER the collector needs NO registry: builder derives source
  identity from the signed bundle manifest (`state.py::source_state` self-populates;
  only gate is the `BUNDLE_NAME` regex), reindex reads the snapshot, the
  planner builds sources from snapshot records. Verified.
- Mutable-state precedents to copy: sqlite stores everywhere (collector scan
  queue, `contracts::jobs`, requester receipts, builder `state.py`) all in
  writable volumes with WAL; atomic hot swaps (reindex `os.replace`, builder
  `current` symlink rename). Containers are `read_only` (compose x-hardening)
  — the API cannot write into a ro mount; writable paths are volumes only.
- Host-based rules are enforced at CONNECT time only (`private_address`,
  `_require_loopback` for tls=false), because today the host is inside the
  secret. Registration moves host/port/database into plain view — an
  improvement: validation becomes possible at registration time.

## Design

**Registry: one shared sqlite** in a new writable volume
(`dbig_registry`), written ONLY by the requester, read by requester +
collector per-request (precedent: every sqlite here is per-volume and WAL;
this one is dual-read — mount the same host path ro into the collector).
Row: `{source_id, kind, host, port, database, user, namespaces, tls,
tls_ca_file, login_file, requester_ids, capabilities, status
(pending_login|active|disabled), registered_by, registered_at,
activated_at?, last_error?}` — **host/port/database/user are not secrets**;
password never appears.

**The credential rule (non-negotiable spine, carries forward THREAT_MODEL
T4/boundary 1):** registration NEVER accepts a password over HTTP — the
payload references where the login JSON will be placed
(`login_file = /run/secrets/sources/<source_id>.json`); a human (operator, or
whichever box-contact the owner names) writes that file out of band. Host-side
file additions are visible through the existing ro bind mount with **no
container restart**. The collector's readiness probe (below) turns
`pending_login → active` on first successful connect; failed connects record
`last_error` and stay pending. There is still no documented password
handoff channel (verified absent) — the p16 reply draft asks each team for
their preferred secure channel; the owner may instead prefer the per-team
collector-replica option (fork, below — owner question pending).

**Endpoints (requester, new scope `sources`):**

- `POST /v1/sources` {source_id pattern + collision-checked, kind, host,
  port, database, user, namespaces, tls, login_file must be under the
  configured `/run/secrets/sources/` prefix} — validates: source_id grammar,
  private-network host (reuse `security::private_address`; refuse public
  hosts at the door), `tls=false` only for loopback hosts (now checkable!),
  namespaces grammar. Answer: `{status: "pending_login"}`.
- `GET /v1/sources` + `GET /v1/sources/{id}` — registry view + `last_error`
  (registration status is exactly the staleness-reporting discipline: state
  with provenance, never a bare label).
- `DELETE /v1/sources/{id}` → status `disabled` (never row-delete — audit;
  bundles and edges keep their source identity forever).
- **No credential route, ever** — an attempt is a typed `CREDENTIALS_REJECTED`
  400, pinned by test.

**Consumers (replacing the two startup snapshots with layer-two checks):**

- Requester `dispatch_scan`: allowed if source_id ∈ TOML-allowed_sources **or**
  registry-active (registry may only ADD; a TOML `[[source]]` collision at
  registration fails — the file wins, keeping the operator override).
- Collector `accept_scan` + `process_next`: resolve the source per request —
  TOML first, else registry-active — building `SourceConfig` on the fly
  (kind/namespaces from the row, login from `login_file`, shared signing key,
  `[defaults]` budgets/TLS, SERVICE_FIELDS equality preserved by construction
  since HTTP settings stay global). `UNKNOWN_SOURCE` semantics unchanged.
- The `tls=false`-loopback connect-time check stays as defense-in-depth.
- p13 refresh and p3 receipts inherit generality for free (they take
  `source_id`).

**Activation is the approval gate:** whoever controls file placement controls
onboarding — an explicit approve endpoint would be a second way (declined in
design; revisit only if the owner wants a `sources-admin` scope later).
Registration itself grants no data access: scans still need a `scan`-scoped
call and the requester capability policy.

## Steps (TDD order)

1. Failing tests: register → `pending_login` → drop login file at the fixture
   path → scan succeeds → `active`; register with a password field in the
   payload → 400 `CREDENTIALS_REJECTED`, never stored; public host → 400;
   `tls=false` + non-loopback → 400 at REGISTER time (improvement over today);
   TOML-collision → 409; disabled source → scans refused while old bundles
   still assemble; requester restart loses nothing (registry survives);
   collector sees registry writes without restart (shared-ro-mount fixture).
2. `dbig_contracts`: registry row model + scope name; requester
   `sources_api.py` routes; shared `registry.py` (sqlite) in contracts
   (requester writes, both read) — F2 single implementation.
3. Collector per-request resolution; compose volume + ro mount; DEPLOY step 5
   rewritten for the new path (TOML documented as bootstrap/operator floor),
   B10: the compose/DEPLOY changes are the committed files; registry volume
   added to DEPLOY's backup-inventory line (it becomes as unrecoverable as
   secrets — say so in J13 docs).
4. Docs: USER_MANUAL:239 line amended (self-service registration, file-only
   credentials), THREAT_MODEL new boundary paragraph (hosts now registered in
   the clear; credentials still never traverse HTTP, still collector-only),
   ARCHITECTURE data-contract gains the registry, API.md regen.

## Open forks — asked of the owner (recorded in the README decision log)

- **F-a credential channel** (the design above = option A: HTTP registration +
  out-of-band login file). Alternative B: per-team collector replica on THEIR
  box holding their own credentials (the deleted `compose.sources.yaml`
  pattern proves single-source replicas; `ScanConfig.collector_urls` already
  routes per source) — then NO credential of theirs ever enters our machine;
  cost: they run a container. A hybrid (A for metadata-only sources, B
  whenever `sample` capability is requested) is coherent.
- **F-b timing**: wave 1 (with the read-throughs) vs wave 3. The ER team's
  msg #5 says they'd rather we own their credentials (`dbig_reader`-equivalent,
  "No new credential handling by us") — leaning A for them; the merge-engine
  team's posture is unknown; the reply draft can present A/B and the owner's
  standing choice steers.

Effort: M–L. Risk: registry/db corruption (WAL + the row set is small — the
backup line is the mitigation); drift between TOML and registry (collision
rule kills the ambiguity).
