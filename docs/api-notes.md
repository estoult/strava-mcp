# Strava API notes

Sanitized reference of Strava API behavior relevant to this project, verified against
the official documentation (developers.strava.com) on 2026-12-11. **Contains no
credentials.** Project-specific secrets live in the workshop root only, outside this repo.

## Base URL

- REST API: `https://www.strava.com/api/v3`
- OAuth token endpoint: `https://www.strava.com/oauth/token`
- All API calls require `Authorization: Bearer <access_token>`.

## Authentication lifecycle

1. One-time authorization (browser): athlete visits
   `https://www.strava.com/oauth/authorize?client_id=...&response_type=code&redirect_uri=...&scope=read`,
   Strava redirects with a `code`; exchange at `POST /oauth/token` with
   `grant_type=authorization_code` for `{access_token, expires_at, refresh_token}`.
2. Access tokens expire after **6 hours**.
3. Refresh: `POST /oauth/token` with `grant_type=refresh_token`, `client_id`,
   `client_secret`, `refresh_token`.
   - If the current access token has > 1 hour left, Strava returns the *existing*
     access token (no churn).
   - **The refresh token rotates**: every successful token request issues a new refresh
     token and the previous one stops working. Clients MUST persist the new one.
4. Revocation/deauthorization: Strava requires webhook handling per API terms for
   production apps; for a single-user read-only tool, a failed refresh (`invalid_grant`)
   is the practical signal that re-authorization is needed.

### Scopes (verified live 2026-12-12)

- `read`: athlete profile + athlete stats — but **NOT** activities. `/activities`
  returns 401 `activity:read_permission: missing` with this scope alone.
- `activity:read` / `activity:read_all`: activity endpoints (`read_all` also covers
  private activities).
- `profile:read_all`: needed for `/athlete/zones` (not used by the MVP tools).

The workshop app was authorized with `read` only → **re-authorization with
`read,activity:read_all` is required** before the activities/streams tools work.

## Rate limits (per application)

- Overall: **200 requests / 15 min**, **2,000 requests / day** (default).
- Read ("non-upload") endpoints: **100 requests / 15 min**, **1,000 requests / day**.
- The 15-minute window resets at natural quarter-hour boundaries (:00, :15, :30, :45);
  the daily limit resets at midnight UTC.
- Exceeding returns **HTTP 429**.

### Response headers (present on every API response)

| Header | Meaning |
| --- | --- |
| `X-RateLimit-Limit` | `"short, long"` — 15-min and daily limits |
| `X-RateLimit-Usage` | `"short, long"` — 15-min and daily usage |
| `X-ReadRateLimit-Limit` | same, for the read-specific limit |
| `X-ReadRateLimit-Usage` | same, read-specific usage |

Design implication: keep request volume low (compact tool calls, pagination with
`per_page` up to 200), and never poll in a loop. A client-side governor that tracks
`X-ReadRateLimit-Usage` is a candidate future improvement.

## Endpoints used by the MVP tools

| Tool | Endpoint | Notes |
| --- | --- | --- |
| `get_athlete_profile` | `GET /athlete` | Authenticated athlete |
| `get_athlete_stats` | `GET /athletes/{id}/stats` | `ytd_*` and `all_*` totals per sport |
| `list_activities` | `GET /activities` | Cursor pagination via `page`/`per_page` (max 200); filters: `before`, `after` (epoch seconds), `type`, `before_epoch`... |
| `get_activity` | `GET /activities/{id}` | 404 for missing/private-without-scope |
| `get_activity_streams` | `GET /activities/{id}/streams` | `key_by_type=true`; keys: `time`, `distance`, `latlng`, `altitude`, `velocity_smooth`, `heartrate`, `cadence`, `watts`, `temp`, `moving`, `calories`, `attrs`, `segment`... |

### Streams specifics

- Response with `key_by_type=true` is `{ "<type>": {"data": [...], "original_size": N, "series_type": ..., "resolution": "low"|"high"} }` —
  each stream value is a **dict**, not a list. (An earlier draft of this note
  documented it as a list, which caused the `points: 0` parsing bug fixed in
  PR #4 — verify shapes against the live API, not from memory.)
- Some series contain `null` values (e.g. `heartrate` when a monitor disconnects) —
  transforms must handle them.
- `time`, `distance` and `calories` are **cumulative** streams (each point is the
  running total: seconds since start / metres / calories). Summing them
  double-counts, so the server reports `total` (the final value) instead of a
  `sum` for these.
- Streams can be large (thousands of points); the server summarizes and downsamples
  instead of returning raw series by default.

## Error semantics

- `400` + `invalid_grant` on the token endpoint → refresh token revoked/expired;
  re-authorization required.
- `401` → invalid/expired access token; refresh and retry once.
- `404` → unknown id, or activity private and scope insufficient.
- `429` → rate limited; see headers above.

## Live verification log (sanitized)

- 2026-12-11 (@qwen): token refresh against the workshop application returned
  HTTP 200; granted scope is `read`; refresh-token rotation behaves as documented.
- `GET /athlete` returned **403** with
  `{"resource": "Application", "field": "Status", "code": "Inactive"}` — the API
  application is currently **inactive** in the Strava dashboard. Live data tools
  are blocked on user action: activate the app (or check its subscription/approval
  state) at https://www.strava.com/settings/api.
- Scope note: only `read` is granted. If private activities are not visible after
  activation, re-authorize with `read_all` (or `activity:read_all`).
- 2026-12-12 (@qwen, post-activation): the app is now **ACTIVE** — `GET /athlete`
  and `GET /athletes/{id}/stats` return 200. However the `read` scope alone is NOT
  sufficient for activities: `GET /activities` returns 401 with an explicit
  missing-permission error, and so does `GET /athlete/zones`:
  - `{"resource": "AccessToken", "field": "activity:read_permission", "code": "missing"}`
  - `{"resource": "AccessToken", "field": "profile:read_all_permission", "code": "missing"}`
  Conclusion: the earlier open question is resolved — `read` does not cover the
  activities endpoint at all. Re-authorization with `read,activity:read_all` is
  required (`profile:read_all` would be needed only for zones, which the MVP tools
  do not expose). Note: scopes are fixed at authorization time; a token refresh
  keeps the old scopes, so re-consent in the browser is unavoidable.
- 2026-12-12 (@qwen, re-consent complete): user re-authorized with
  `read,activity:read_all`; the code exchange returned 200 (one earlier
  authorization code was already expired — codes are short-lived, exchange
  promptly). All five MCP tools verified against the live API: profile,
  activities (10), activity detail, streams, and stats. The live run exposed
  two streams bugs, fixed in PR #4 (`fix/streams-data-correctness`):
  1. `key_by_type=true` returns a **dict** per stream, but the parser only
     handled a list — every stream reported `points: 0`. Fixed; regression
     test added.
  2. `time`/`distance`/`calories` are cumulative; the old `sum` aggregate
     double-counted (a 10.13 km run reported 13,403,893). Now reported as
     `total` (final value): `distance.total = 10130.3`.
- Rate-limit budget observed during verification: ~16 read calls per run —
  far inside the 200 reads/15 min and 2000 reads/day limits.

## Sources

- https://developers.strava.com/docs/getting-started/
- https://developers.strava.com/docs/authentication/
- https://developers.strava.com/docs/rate-limits/
- https://strava.github.io/api/ (V3 reference)