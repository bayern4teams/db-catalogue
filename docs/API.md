# API

Every route and field of the five services, generated from their live OpenAPI
documents by `python scripts/export_api_docs.py`—do not hand-edit. Every call
needs a caller key in the `Authorization: Bearer <key>` header (owner decision 16,
2026-11-21); the documentation routes `/docs`, `/redoc` and `/openapi.json` answer
without one (owner decision, 2026-11-28). Scopes per route are listed
under each service. Replace `<app-machine address>` with the host address; the
ports are the `deploy/.env` settings named in the headings.

## collectors (`COLLECTOR_PORT`, default 8441)

Health: `GET /healthz` (no key).

### `POST /v1/collector/scan-requests`

Post Scan

Request body (`SignedScanRequest`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `request` | ScanRequest | yes | The scan request itself, unchanged. |
| `key_id` | string | yes | Which signing key signed it; the collector knows its keys. |
| `signature` | string | yes | HMAC-SHA-256 hex of the canonical request, verifying the sender. |

Response body (`ScanReceipt`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `ir_version` | string | no | Receipt format version, major 1 only. |
| `request_id` | string | yes | The `id` of the scan request this receipt answers. |
| `status` | `submitted` / `queued` / `running` / `complete` / `failed` | yes | How far the scan got; poll until `complete` or `failed`. |
| `received_at` | string(date-time) | yes | UTC time the collector accepted the request. |
| `bundle_path` | string or null | no | Where the sealed bundle was written, once complete (shared volume path). |
| `error` | string or null | no | Why the scan failed (an operator message, never raw connection details); absent unless status is `failed`. |

Status codes: 200, 422.

### `GET /v1/collector/scan-requests/{request_id}`

Get Scan

| Path/query parameter | Type | Required |
| --- | --- | --- |
| `request_id` | string | yes |

Response body (`ScanReceipt`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `ir_version` | string | no | Receipt format version, major 1 only. |
| `request_id` | string | yes | The `id` of the scan request this receipt answers. |
| `status` | `submitted` / `queued` / `running` / `complete` / `failed` | yes | How far the scan got; poll until `complete` or `failed`. |
| `received_at` | string(date-time) | yes | UTC time the collector accepted the request. |
| `bundle_path` | string or null | no | Where the sealed bundle was written, once complete (shared volume path). |
| `error` | string or null | no | Why the scan failed (an operator message, never raw connection details); absent unless status is `failed`. |

Status codes: 200, 422.

## catalog-builder (`BUILDER_PORT`, default 8442)

Health: `GET /healthz` (no key).

### `POST /v1/builder/assemblies`

Start

Request body (`AssemblyBody`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `bundles` | list[string] | yes | Finished scan request ids (one bundle each) to join into one snapshot. |

Status codes: 202, 422.

### `GET /v1/builder/assemblies/{job_id}`

Status

| Path/query parameter | Type | Required |
| --- | --- | --- |
| `job_id` | string | yes |

Status codes: 200, 422.

## requester (`REQUESTER_PORT`, default 8443)

Health: `GET /healthz` (no key).

### `POST /v1/catalogue/questions`

Question Route

Request body (`QuestionBody`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `question` | string | yes | The catalogue question, in plain words. A lineage question is refused with LINEAGE_REQUIRES_PLANNER: the planner answers those. |

Response body (`QuestionResponse`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `answer` | string | yes | The model's own text about the retrieved metadata. Not a catalogue fact: a link it describes is established only by an entry in relationships. |
| `citations` | list[string] | yes | The retrieved IDs the answer cites. |
| `relationships` | list[object] | yes | The only catalogue facts about links: one entry per cited stored edge, written by code from that edge (names, columns, status, metadata-only evidence). |

Status codes: 200, 422.

### `POST /v1/catalogue/reindex`

Reindex Route

Status codes: 200.

### `GET /v1/catalogue/search`

Search Route

| Path/query parameter | Type | Required |
| --- | --- | --- |
| `query` | string | no |
| `source_id` | string or null | no |
| `kind` | string or null | no |
| `data_type` | string or null | no |
| `tag` | string or null | no |
| `capability` | string or null | no |
| `evidence_status` | string or null | no |
| `max_age_seconds` | integer or null | no |
| `limit` | integer | no |
| `offset` | integer | no |
| `match` | `all` / `any` | no |

Status codes: 200, 422.

### `POST /v1/catalogue/search`

Search Post Route

Request body (`SearchRequest`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `query` | string | no | Words to look for; matched as prefixes against names, owning tables and comments. Empty means every entry the other filters allow. |
| `source_id` | string or null | no | Only entries from this source (`sources.toml` id). |
| `source_ids` | list[string] or null | no | Several sources at once; set by `ask` when a question names an engine or a source. |
| `objects_only` | boolean | no | Only tables, collections and views; set by `ask` for a list question. |
| `kind` | string or null | no | Only this entry kind: `table`, `field`, `view`, `collection`, ... |
| `data_type` | string or null | no | Only fields of this data type, for example `varchar` or `bigint`. |
| `type_category` | string or null | no | Only fields whose type falls in this category of `type_categories`; set by `ask` for a question about a type (B6). |
| `tag` | string or null | no | Only entries carrying this operator tag. |
| `capability` | string or null | no | Only entries collected with this capability (`metadata`, `sample`). |
| `evidence_status` | string or null | no | Only relationships in this review state (`proposed`, `confirmed`, ...). |
| `max_age_seconds` | integer or null | no | Drop entries whose scan is older than this; the answer says PARTIAL when anything was dropped. |
| `limit` | integer | no | Most results to return (1 to 100). |
| `offset` | integer | no | Skip this many ranked results; use with limit to page. |
| `match` | `all` / `any` | no | `all`: every term must match, for an operator's explicit query. `any`: entries are ranked by how well they match any term, for a question in natural language, where requiring every word would match nothing. |

Status codes: 200, 422.

### `POST /v1/scan-requests`

Scan Route

Request body (`ScanBody`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `request` | ScanRequest | yes | The scan request to run. |
| `adapter` | `bundle` / `http` | yes | `http`: the requester signs and hands the scan to the collector service. `bundle`: a scheduler-signed bundle dropped on the shared volume. |

Status codes: 200, 422.

### `GET /v1/scan-requests/{request_id}`

Status Route

| Path/query parameter | Type | Required |
| --- | --- | --- |
| `request_id` | string | yes |

Status codes: 200, 422.

## planner (`PLANNER_PORT`, default 8444)

Health: `GET /healthz` (no key).

### `POST /v1/join-paths`

Join Paths

Request body (`PathRequest`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `from_id` | string | yes | Catalogue object id (`object:...`) to start from. |
| `to_id` | string | yes | Catalogue object id to reach. |
| `max_hops` | integer or null | no | Longest path to look for (default 6). |
| `max_paths` | integer or null | no | Most paths to return (default 5). |

Status codes: 200, 422.

### `POST /v1/lineage/paths`

Find lineage paths

Request body (`PathRequest`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `from_id` | string | yes | Catalogue object id (`object:...`) to start from. |
| `to_id` | string | yes | Catalogue object id to reach. |
| `max_hops` | integer or null | no | Longest path to look for (default 6). |
| `max_paths` | integer or null | no | Most paths to return (default 5). |

Status codes: 200, 422.

### `POST /v1/planner/graph`

Graph

Status codes: 200.

### `POST /v1/plans`

Plans

Request body (`PlanRequest`):

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `path_id` | string | yes | A `path_id` from `POST /v1/join-paths` or `/v1/lineage/paths`. |
| `max_rows` | integer or null | no | Row cap written into the plan; the plan is never run by the planner. |

Status codes: 200, 422.

## contracts (`CONTRACTS_PORT`, default 8445)

Health: `GET /healthz` (no key).

### `GET /v1/contracts/schemas`

Schema Names

Status codes: 200.

### `GET /v1/contracts/schemas/{name}`

Schema

| Path/query parameter | Type | Required |
| --- | --- | --- |
| `name` | string | yes |

Status codes: 200, 422.

### `POST /v1/contracts/validate/{record_type}`

Validate

| Path/query parameter | Type | Required |
| --- | --- | --- |
| `record_type` | string | yes |

Status codes: 200, 422.
