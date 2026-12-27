# p14 — async questions (202 + polling) — BACKLOG, plan only

Ask covered: msg#4 strong 6 (fixed timeout under shared-model load). Owner
decision D4: backlog until load evidence; the timeout half of the complaint is
already config (`deploy/config/requester.toml`, `[requester.answer]
timeout_seconds = 60`; code default 20) and is corrected in docs by p5.

## Evidence that decides "now vs not"

Trigger to schedule: any `MODEL_TIMEOUT` 503 observed in production
(`LANGFUSE` traces / request logs) more than once a day on the requester, or
the merge-engine's dedicated-model ask turning into a shared-load incident.
Record the trigger check as a monthly ledger line, not a feeling.

## Design (already sketched — nothing novel needed)

- The question handler already exists; wrap its model-call segment in the
  builder's proven pattern: `dbig_contracts.jobs` (SQLite queue,
  submit/claim/finish, crash requeue) run by a worker inside the requester
  `serve` process (same pattern as the collector's `run_worker`).
- `POST /v1/catalogue/questions` gains `Prefer: respond-async` → 202
  `{id, location}`; `GET /v1/catalogue/questions/{id}` mirrors the builder's
  assembly-job body (`queued|running|complete|failed`, `result` = the current
  synchronous body verbatim, `error` = today's typed failure codes).
  Synchronous default unchanged: nobody's existing integration breaks.
- Timeout semantics move with the work: the job's model call keeps
  `timeout_seconds`; queue saturation answers 429 with the p4 headers, not 503
  (the load symptom disappears without touching the model).
- The "dedicated model" half of their ask is deployment, not code:
  `[requester.answer] base_url` already points wherever config says — a
  dedicated vLLM instance is an ops ticket (add to the p16 reply as
  "possible, your call on the GPU").

## First implementation step when unscheduled-stopped

One failing test: with a stand-in model that sleeps past `timeout_seconds`,
the async route still returns 202 immediately and the job later fails
`MODEL_TIMEOUT` — proving the 202 never waits on the model. Everything else
copies existing code paths.

Effort when scheduled: S (the queue, poll route and job bodies exist; this is
a third instance, not machinery).
