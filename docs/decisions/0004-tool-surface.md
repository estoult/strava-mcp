# ADR-0004: Tool surface — five read-only tools, shaped output

- Status: accepted (open for review)
- Date: 2026-12-11

## Context

The workshop brief asks for a small, reliable initial release rather than a full API
wrapper, with outputs an LLM can consume without burning context. Strava's raw
payloads are large (activity objects carry dozens of fields; streams carry thousands
of points) and the app's rate limits are modest (100 read requests / 15 min).

## Decision

Milestone 1 ships exactly five read-only tools:

1. `get_athlete_profile` — `GET /athlete`, trimmed fields.
2. `get_athlete_stats` — `GET /athletes/{id}/stats`, ytd + all-time totals shaped.
3. `list_activities` — `GET /activities` with `after_date`/`before_date` (ISO),
   `activity_type`, `limit` (≤200, paginated internally up to the limit).
4. `get_activity` — `GET /activities/{id}`, trimmed fields.
5. `get_activity_streams` — `GET /activities/{id}/streams` with `key_by_type=true`,
   returning per-key **summary statistics** plus an optional downsampled series
   (default cap 200 points/key) instead of raw arrays.

Explicitly deferred: uploads/edits (write scope), segments, clubs, gear, routes,
comments/kudos endpoints, coaching summaries, webhooks.

## Output principles

- Units converted for humans: meters→km (2 decimals), m/s→km/h (1 decimal).
- Durations: raw seconds **and** a human string.
- Null/missing fields omitted rather than returned as `null` noise.
- Descriptions truncated to 200 chars with an ellipsis marker.
- Streams: `null` values excluded from stats; series downsampled by stride when
  longer than `max_points`; `original_size` reported so the LLM knows it's a sample.

## Consequences

- Every tool call costs ≤ a handful of read requests; pagination keeps `list_activities`
  within budget even for large limits.
- Adding a tool later is additive; removing/changing shapes is a breaking change for
  the bundled skill and must be called out in the PR.