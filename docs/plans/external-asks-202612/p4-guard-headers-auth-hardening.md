# p4 — ServiceGuard: rate-limit + version headers; caller-key hardening

Asks covered: msg#4 strong 5 first half (Retry-After / rate-limit headers),
msg#1 nice-to-have (version/commit header), msg#1 #8a (the bearer-key drift
claim). Status today: **limits exist, headers absent; the drift claim is not a
bug (verified) but deserves hardening.**

## Current state (verified at 30a750a)

- `dbig_contracts.service::ServiceGuard` runs a per-caller sliding 60 s window;
  over the limit it answers `429 {"error":{"code":"RATE_LIMITED"}}` with no
  `Retry-After` and no `X-RateLimit-*` (the only headers the stack ever sets
  are content-type/length via `_json`).
- Limits: requester/planner/builder default 60 per minute
  (`max_requests_per_minute`, config-driven); contracts hardcodes 120
  (`MAX_REQUESTS_PER_MINUTE`); the collector sets none (unlimited).
- Drift claim #8a, verified by reading the code path: compose mounts
  `DBIG_CALLER_KEYS_FILE`; `security::service_keys` takes the keys-file branch
  whenever that env is set, and when it is unset the fallback
  `secret_from_env("DBIG_CALLER_KEYS_FILE")` fails closed (`secret_from_env`
  refuses unset/blank). There is **no reachable path where a bearer token is
  compared to the keys-file path** — `authenticate` only hashes against stored
  `CallerKey.sha256` entries. The config line `api_key_env =
  "DBIG_CALLER_KEYS_FILE"` (`deploy/config/requester.toml:8`) is a deliberate
  no-op with a comment; their claim misreads it. Still confusing → harden.
- Empty-string subtlety: if `DBIG_CALLER_KEYS_FILE` were exported as `""`,
  `if keys_file:` is falsy and the fallback runs; `secret_from_env` raises on
  an unset variable — verify it also raises on *set-but-empty* (docstring
  claims it does: "a variable set to whitespace must stop the caller"); pin
  that with a test rather than trusting it.

## Design

1. **Headers, one middleware change** (F2): on every guarded response,
   `X-RateLimit-Limit`, `X-RateLimit-Remaining` (window after this call),
   `X-RateLimit-Reset` (epoch seconds when the oldest timestamp ages out); on
   429 also `Retry-After` (same value, integer seconds). Callers with no limit
   (collector) get none of these (absence means unlimited — document it).
2. **`X-DBIG-Version`** (and `X-DBIG-Commit` when present): set from env
   `DBIG_VERSION` / `DBIG_COMMIT` which `deploy/compose.yaml` already passes
   (`DBIG_VERSION` is today only the image tag) — unset envs omit the header.
   Read once at guard construction, not per request.
3. **Contracts limit configurable:** replace the hardcoded 120 with the same
   `max_requests_per_minute` config pattern the other services use (default
   120 to keep behaviour).
4. **Key hardening:** in `service_keys`, refuse when `token_env` names the
   same variable as `KEYS_FILE_ENV` ("the caller-keys file variable is not a
   bearer token; set api_key_env to a dedicated variable") — and change
   `deploy/config/requester.toml` to `api_key_env = "DBIG_REQUESTER_TOKEN"`
   (compose adds the var; the error message names it). This makes the drift
   claim's scenario impossible by construction instead of by comment.

## Steps

1. Failing tests in `tests/test_service_security.py`: headers present on 200
   and correct on 429 (`Retry-After >= 1` and monotonic window math); version
   header follows env; contracts honors a config limit; `service_keys` refuses
   the self-referential `api_key_env`; set-but-empty
   `DBIG_CALLER_KEYS_FILE` fails closed (pins the existing promise).
2. Implement in `service.py` + `security.py` + deploy config/compose trio.
3. Docs: USER_MANUAL §rate-limit (numbers, headers, what to do on 429);
   API.md header line via the generator's template note.

## Reply to the sender (part of p16)

Tell them: the bearer-becomes-path path does not exist (with the two code
citations), we hardened the config anyway in commit X; their `/static` point is
valid and is fixed in p5; their per-route-scopes and missing-error-codes points
are valid and are fixed in p5.

Effort: S. Risk: header names are our namespace (`X-DBIG-*`), standard ones
only where defined by RFC (Retry-After).
