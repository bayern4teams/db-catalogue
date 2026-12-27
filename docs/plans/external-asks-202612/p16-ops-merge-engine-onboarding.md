# p16 — ops: merge-engine onboarding (caller keys, their origins, the written reply)

Asks covered: msg#1 #5 (reachability, caller key, staleness endpoint — the
staleness endpoint is p3), msg#1 #6 + msg#2 prereq (catalogue their origins),
msg#1 #8 verdicts owed back, msg#5's account posture ("DBIG-owned read-only
role, we won't send you a connection string" — matches our LOCAL_RUN §2
verified accounts exactly). Status today: **all possible with config + one
secret ceremony; no code needed except p3.**

## Facts to state in the reply (verified at 30a750a)

- Services bind the LAN IP only (`host_ip: LAN_IP:8443`), container-internal
  8443; host ports: collector **8441**, builder **8442**, requester **8443**,
  planner **8444**, contracts **8445** (`deploy/.env.example`, compose).
  Their message guessed "8441–8445" right; **their scope names map:**
  `search/scan/reindex/ask` exist on the requester, `plan` exists as planner
  scope `plan` (+`graph`), there is **no `reindex` on builder** — reindex is a
  requester scope; `assemble` is builder's.
- Plain LAN HTTP requires `DBIG_ALLOW_PLAIN_LAN=1` (default off; refuses
  otherwise — `security::plain_lan_allowed`); `deploy/.env.example` ships
  `=1` (owner decision 12) but whether the **running** app machine has it is a
  live fact I could not verify from this repo. **Open item for the owner:**
  which machine runs the deployment (USER_MANUAL calls it "the app machine")
  and its current env.
- Keys: caller generates `openssl rand -hex 32`, sends only the SHA-256;
  operator adds `{caller, sha256, scopes, expires_at}` to the per-service key
  file (`deploy/secrets/caller-keys-<service>.json`), force-recreate to
  reload. Merge-engine needs entries in THREE files under one caller name
  `merge-engine` (same token OK): requester (`search, scan, reindex` — skip
  `ask` unless they ask), planner (`plan`), builder (`assemble`; `decisions`
  and `refresh` scopes only if they're trusted, post-p12/p13). Expiry:
  90 days, rotation by dual-hash listing.
  UPDATE (owner D8, 2026-12-27): merge-engine IS trusted — `decisions` and
  `refresh` are granted at issuance (they take effect the day p12/p13 ship;
  unknown scopes on a key file are inert until then, `permits` matches by
  name). `enrichment-engine` already holds the read-grant template (live,
  expires 2027-06-01) — mirror its shape.

## Their origins (testdiffbot :5401 + zoominfo/linkedin :8101/:8104)

MEASURED LIVE 2026-12-27 (answer to their ask #6, first hand): **already
registered AND already scanned once.** `deploy/sources.toml` on 42 carries all
three (`diffbot-pg` postgresql ns `diffbot`; `zoominfo-ch` clickhouse ns
`testzoominfo`; `linkedin-ch` clickhouse ns `testlinkedin` — note: the
zoominfo/linkedin engines are ClickHouse, not Postgres, despite the message's
phrasing); login files present; bundles `diffbot-pg-1`, `zoominfo-ch-2`,
`linkedin-ch-2` assembled into the live snapshot (3 sources, 402 entries, 80
relationship rows in the requester index). What is actually true: the
snapshot is STALE (`as_of` 2026-11-25 — one month) and `completeness: partial`
with `partial_reasons = [MODEL_REVIEW_FAILED, MODEL_TIMEOUT]` — their two
complaints ("partial" opacity, model timeouts) observed live by us. The
`dbig_reader` PG role pre-exists with an operator-known password (found
existing; nothing was created or modified on `<bench-box address>` by this plan round).
Action for the wave: re-run the refresh once p13/p17 land, then reply to them
with the key offer + this status. What stays true regardless of mechanism is
the ACCOUNT SPEC (below): every engine needs a least-privilege read-only
account, and that account's fields are exactly what p17's registration payload
carries (host, port, database, user, namespaces, and the account's password
once, at registration). Until p17 ships, the TOML path (DEPLOY step 5) still
works.

We CAN accept them with zero code: one `[[source]]` block per database in
`deploy/sources.toml` + a scan capability `metadata` + scan requests as they
already know how to send. What we need FROM them (the account-spec reply,
from LOCAL_RUN §2 — all verified against the pinned versions):

- PostgreSQL: a role with `USAGE` on the schema(s) + `SELECT` on the catalog
  relations and `pg_stats` (SELECT on pg_stats is what makes profiles appear —
  measured: 0 profiles without, 24 with); `dbig_reader` naming welcome.
  TLS: CA file, or same-LAN plaintext only while `DBIG_ALLOW_PLAIN_LAN=1` and
  per-source `tls = false` (loopback/LAN rules per source).
- ClickHouse (if :8101/:8104 are CH): user with `readonly = 2` +
  `SHOW TABLES, SHOW COLUMNS` (readonly=1 breaks the scan — measured);
  `SHOW` grants in the reply's example GRANT.
- MongoDB (if not CH): built-in `read` role, and note our live-check posture:
  the server must have `--auth` for role checks to mean anything.
- **They must tell us which engine :8101 and :8104 are** — the message says
  "stacks", and ports tell us nothing. Not guessing (their names, their box).
- Namespaces (databases/schemas) to include, and a contact for scan-request
  approval (scans pass requester policy: scopes ⊆ sources.toml, capability
  `metadata` default; `sample` capability — needed for RI defects p8 and the
  bigger samples p7 — is a separate per-source policy line the owner sets).
- Sequencing honesty for their incentive offer (msg#2): the "free precision
  harness" only starts producing stats for them after their origins are
  catalogued AND our cross-source candidates reach their review screen
  (post-p1 + p3). Say that plainly, no overpromise.

## Deliverables of this workstream

1. Draft files (committed here, placeholders only — B6):
   `sources.merge-engine.toml.draft` snippets (one block per engine pattern)
   and the key-file entries template with the scopes above.
2. `reply-merge-engine.md` (draft in this folder, the owner sends it):
   - per-message verdict table (every numbered ask: accepted + plan link /
     corrected (bearer claim: not reachable — with the two citations; timeout:
     already config; /openapi.json: already open since 0.1.1) / accepted-with-
     policy (enum labels, D1) / declined (none) / ops (this file));
   - the key plan and what to send us (SHA-256 + caller + scopes + expiry);
   - the account spec + the two questions (:8101/:8104 engines; namespaces);
   - our commitments back (mirror of theirs): we ship every number with
     method + scope + freshness; `tentative` never becomes ours; decisions via
     p12 carry human identity only.
3. The key ceremony + sources.toml + requester policy lines on the app
   machine, executed through committed deploy files only (B10), once the owner
   names the machine and their key hashes arrive.

Effort: S (drafts) + a supervised ops session. Blocked on: owner's machine
name/env answer; their engine/namespaces answer; their key hashes.
