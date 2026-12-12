---
name: strava
description: Read-only Strava access — athlete profile, training stats, activity lists/details, and per-stream summaries (pace, heart rate, altitude, power). Use when the user asks about their Strava activities, training history, or performance data. All tools are read-only; nothing is ever uploaded or modified.
---

# Strava (read-only)

Tools are exposed as `mcp_strava_*`: `get_athlete_profile`, `get_athlete_stats`,
`list_activities`, `get_activity`, `get_activity_streams`.

## What the data means

- Distances are km, speeds km/h, elevations m. Durations come as raw seconds
  (`*_s`) and a human string (`*_human`).
- `get_activity_streams` returns **summary statistics** (points/min/max/mean)
  plus a **downsampled sample** (`sampled_series`, capped by `max_points`,
  default 200) of each requested stream — not the full series. `original_size`
  tells you how many raw points the sample came from. Do not present a sampled
  series as complete data.
- Strava data is incomplete by nature (device dropouts, manual entries, missing
  streams). Never infer fitness, recovery, or readiness from gaps; say when the
  data does not cover something.
- `latlng` summaries contain a point count only — no coordinates.

## Rate limits (respect them)

Strava allows ~100 read requests per 15 minutes and ~1,000 per day for this
application. A `get_activity_streams` call is one request; `list_activities`
paginates internally. Prefer `list_activities` over many `get_activity` calls.
On HTTP 429 the tool reports the reset time — wait, do not retry in a loop.

## Error recovery

- **Authentication error / `invalid_grant`:** the refresh token was revoked or
  expired. Tell the user to re-run the one-time browser authorization (see
  setup below) — do not retry.
- **403 "Application Inactive":** the Strava API app is deactivated in the
  Strava dashboard; the user must activate it. Not fixable from here.
- **404 on an activity:** the activity may be private and the app only has
  `read` scope, or the id is wrong. Mention both possibilities.
- **Missing fields:** optional fields are omitted when Strava returns null —
  absence is meaningful, not a bug.

## Setup (one-time, per machine)

1. Install [uv](https://docs.astral.sh/uv/) if not present (`uv` provides
   `uvx`, which launches the server).
2. Create a Strava API application at https://www.strava.com/settings/api
   (website/authorization callback domains may be `localhost` for personal use).
3. Put the credentials in the **Hermes profile's `.env`** (e.g.
   `~/.hermes/.env`, or `$HERMES_HOME/.env` for a profile) — *not* just the
   shell environment; MCP `${VAR}` resolution reads the profile secret scope:

   ```
   STRAVA_CLIENT_ID=***
   STRAVA_CLIENT_SECRET=***
   ```

   Optionally `STRAVA_REFRESH_TOKEN=<bootstrap token>` for first run and
   `STRAVA_MCP_STATE_DIR=<dir>` to relocate the token cache.
4. One-time browser authorization (grants the refresh token the server then
   rotates and caches itself):

   ```
   https://www.strava.com/oauth/authorize?client_id=<CLIENT_ID>&response_type=code&redirect_uri=https://localhost&scope=read,activity:read_all
   ```

   Exchange the returned `code` once at `POST https://www.strava.com/oauth/token`
   (`grant_type=authorization_code`) and set `STRAVA_REFRESH_TOKEN` to the
   `refresh_token` from that response. The server persists rotated tokens in its
   state directory afterwards; `STRAVA_REFRESH_TOKEN` is only needed for
   bootstrap.
5. Restart Hermes so the MCP server is (re)launched.

## Scope notes

The app may be granted only `read`. If private activities are invisible
(404s), re-authorize with `activity:read_all` (or `read_all`). Request only the
scopes actually needed.