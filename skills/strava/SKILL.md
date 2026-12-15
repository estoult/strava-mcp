---
name: strava
description: Read-only Strava access — athlete profile, training stats, activity lists/details, and per-stream summaries (pace, heart rate, altitude, power). Use when the user asks about their Strava activities, training history, or performance data. All tools are read-only; nothing is ever uploaded or modified.
---

# Strava (read-only)

Native Hermes tools, namespaced `strava_*`: `strava_get_athlete_profile`,
`strava_get_athlete_stats`, `strava_list_activities`, `strava_get_activity`,
`strava_get_activity_streams`. Every request goes to strava.com through
Hermes-managed OAuth — the plugin never holds, refreshes or stores a token.

## What the data means

- Distances are km, speeds km/h, elevations m. Durations come as raw seconds
  (`*_s`) and a human string (`*_human`).
- `strava_get_activity_streams` returns **summary statistics**
  (points/min/max/mean) plus a **downsampled sample** (`sampled_series`, capped
  by `max_points`, default 200) of each requested stream — not the full series.
  `original_size` tells you how many raw points the sample came from. Do not
  present a sampled series as complete data.
- Strava data is incomplete by nature (device dropouts, manual entries, missing
  streams). Never infer fitness, recovery, or readiness from gaps; say when the
  data does not cover something.
- `latlng` summaries contain a point count only — no coordinates.

## Rate limits (respect them)

Strava allows ~100 read requests per 15 minutes and ~1,000 per day for this
application. A `strava_get_activity_streams` call is one request;
`strava_list_activities` paginates internally. Prefer `strava_list_activities`
over many `strava_get_activity` calls. On HTTP 429 the tool reports the reset
time — wait, do not retry in a loop.

## Error recovery

- **"Unknown provider 'strava:strava'" from `hermes auth add`:** the plugin
  is not installed — the command resolves OAuth clients from *installed*
  plugins. Install/enable it first (`hermes plugins install estoult/strava-mcp`),
  then sign in.
- **Error mentions `hermes auth add strava:strava`** (missing, revoked or
  changed sign-in): this Hermes profile has no usable Strava sign-in. Ask the
  user to run that command in their own terminal — do not retry in a loop.
- **401 / token revoked or deauthorized:** same — the user re-signs in with
  `hermes auth add strava:strava`. Hermes retires dead grants automatically;
  there is nothing to clean up manually.
- **403 "Application Inactive":** the Strava API app is deactivated in the
  Strava dashboard; the user must activate it. Not fixable from here.
- **404 on an activity:** the activity may be private and the grant's scopes
  insufficient, or the id is wrong. Mention both possibilities.
- **Missing fields:** optional fields are omitted when Strava returns null —
  absence is meaningful, not a bug.

## Setup (one-time, per Hermes profile)

1. Create a Strava API application at https://www.strava.com/settings/api and
   set its **Authorization Callback Domain** to `localhost` (the sign-in
   listener binds 127.0.0.1; the domain just has to match).
2. Put the app's credentials in **this Hermes profile's `.env`** (secret scope)
   — `hermes auth add` reads them from there:

   ```
   STRAVA_CLIENT_ID=***
   STRAVA_CLIENT_SECRET=*** client secret>
   ```

3. Install/enable the plugin (catalog: `strava`, or Git:
   `hermes plugins install estoult/strava-mcp --ref <sha>`), then restart
   Hermes. **Install first:** `hermes auth add strava:strava` resolves the
   OAuth client from the *installed* plugin — before install it fails with
   "Unknown provider".
4. Sign in once from a terminal (not from an agent session or cron):

   ```
   hermes auth add strava:strava
   ```

   A browser opens for Strava consent (`read` + `activity:read_all`). Hermes
   stores the grant in the profile's `auth.json` and refreshes/rotates it
   automatically from then on — Strava rotates its refresh token on every use,
   and Hermes persists the newest one.

## Scope notes

The sign-in requests `read` + `activity:read_all`. If private activities are
invisible (404s), the app may have been authorized with fewer scopes — re-run
`hermes auth add strava:strava` and check the consent screen.