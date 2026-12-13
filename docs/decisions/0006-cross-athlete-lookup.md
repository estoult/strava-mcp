# ADR-0006: Cross-athlete lookup — investigated, not implemented

- Status: accepted
- Date: 2026-12-13

## Context

The question was raised whether the tool surface should grow a way to look up
*another* athlete — a friend — by name or by id, so an agent could "analyse a
friend's" training. Before designing anything, the possibility was verified
against the live Strava API (read-only probes with the workshop application)
together with the current official reference and the API changelog; the evidence
is recorded, sanitized, in `docs/api-notes.md`.

## Findings (live-verified 2026-12-13)

| Capability | Verdict | Evidence |
| --- | --- | --- |
| `GET /athletes/{id}` — profile of another athlete | unavailable | bare `403 {"message":"Forbidden","errors":[]}`; endpoint absent from the current reference |
| `GET /athletes/{id}/stats` — another athlete's totals | unavailable | bare 403; docs now say the id "must match the authenticated athlete" |
| Athlete search by name | never existed | no such endpoint in any reference version |
| Friends / followers list | never existed | only `friend`/`follower` flags and `friend_count`/`mutual_friend_count` counts on athlete objects |
| Club members (a potential name→id source) | removed 2026-09-01 | changelog: club endpoints retired |
| Kudoers / commenters (a potential name→id source) | no athlete id | live probe: entries carry only `firstname`/`lastname`/`resource_state` |

Error-shape note: Strava scope errors carry `resource`/`field`/`code` in the
response body. A field-less `403` is endpoint-level lockdown — no additional scope
or re-consent can change it.

Platform direction: Strava is actively shrinking third-party access (club
endpoints removed, Explore Segments restricted to Extended Access Tier, base URL
migration to `api-v3.strava.com` from 2027-01-04, paid tiers and connected-athlete
caps). Expect further lockdowns, not relaxations.

## Alternatives considered

1. **Public web-page fallback.** `https://www.strava.com/athletes/{id}` returns 200
   logged out and embeds `__NEXT_DATA__.props.pageProps.athlete` (name, avatar,
   badge, visibility setting) plus an `ld+json` Person block. Rejected as a product
   feature: unofficial and fragile (embeds change on redesigns), and the API
   Agreement's clause against uses that "replicate Strava sites, services or
   products" makes scraping-adjacent tooling a token-revocation risk — especially
   in a public repository.
2. **Local friends registry** (user-curated name→id map, optionally verified
   against the public page). Technically workable, but it would ship an unofficial
   component for marginal value. Declined by the maintainer: if the platform
   provides no clean path, the intent is that applications should not do it.
3. **Re-authorize with broader scopes** (e.g. `profile:read_all`). Rejected: the
   403s are not scope errors (see error-shape note) — re-consent would burn a
   manual browser step for a guaranteed no-op.

## Decision

Do not implement cross-athlete lookup, by id or by name. The MCP surface remains
single-athlete and read-only. "Analyse a friend" is out of scope by platform
design, not for lack of effort.

## Consequences

- No new tools, dependencies, or scraping code in the repository; ADR-0004's tool
  surface is unchanged.
- `docs/api-notes.md` carries the verification log, so future sessions neither
  re-probe the dead ends nor re-propose the feature as if it were unexplored.
- If Strava's policy changes (e.g. a friends endpoint returns), revisit through a
  new ADR — re-verify with live probes first, because the reference has
  historically lagged removals.