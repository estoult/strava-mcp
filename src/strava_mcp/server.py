"""MCP tool surface.

mcp 2.x note: FastMCP was renamed to MCPServer (mcp.server.mcpserver).
Tools are thin: config -> client -> transforms. All tools are read-only and
annotated with readOnlyHint.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timezone
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import transforms
from .auth import TokenManager
from .client import StravaClient
from .config import Config, ConfigError

READ_ONLY = ToolAnnotations(read_only_hint=True)

_INSTRUCTIONS = (
    "Read-only access to one athlete's Strava data: profile, training stats, "
    "activities and per-stream summaries. Every tool is read-only. If a tool "
    "reports an authentication error, the user must re-authorize the Strava "
    "app (see the setup instructions); do not retry in a loop. Respect Strava "
    "rate limits: prefer list_activities over many get_activity calls."
)

mcp = MCPServer("strava", instructions=_INSTRUCTIONS)

_client: StravaClient | None = None


def _get_client() -> StravaClient:
    """Lazily build the singleton client from environment configuration."""
    global _client
    if _client is None:
        try:
            config = Config.from_env()
        except ConfigError as exc:
            raise RuntimeError(str(exc)) from exc
        _client = StravaClient(TokenManager(config), config.base_url)
    return _client


def _parse_date(value: str | None, name: str) -> int | None:
    """ISO date (YYYY-MM-DD, interpreted as UTC midnight) -> epoch seconds."""
    if value is None or not str(value).strip():
        return None
    try:
        parsed = datetime.strptime(str(value).strip(), "%Y-%m-%d").replace(
            tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise ValueError(
            f"{name} must be an ISO date in YYYY-MM-DD format, got {value!r}"
        ) from exc
    return calendar.timegm(parsed.timetuple())


@mcp.tool(
    name="get_athlete_profile",
    description=(
        "Get the authenticated Strava athlete's profile: name, location, "
        "FTP, weight. Read-only."
    ),
    annotations=READ_ONLY,
)
async def get_athlete_profile() -> dict[str, Any]:
    client = _get_client()
    raw = await client.get_athlete()
    return transforms.shape_athlete(raw)


@mcp.tool(
    name="get_athlete_stats",
    description=(
        "Get the athlete's year-to-date and all-time training totals per sport "
        "(distance, moving time, elevation gain). Read-only."
    ),
    annotations=READ_ONLY,
)
async def get_athlete_stats() -> dict[str, Any]:
    client = _get_client()
    profile = await client.get_athlete()
    athlete_id = profile.get("id")
    if athlete_id is None:
        raise RuntimeError("Strava profile response did not include an athlete id.")
    raw = await client.get_athlete_stats(int(athlete_id))
    return transforms.shape_stats(raw)


@mcp.tool(
    name="list_activities",
    description=(
        "List recent Strava activities, newest first. Optional filters: "
        "activity_type (e.g. 'Run', 'Ride', 'Swim'), after_date and before_date "
        "as ISO dates (YYYY-MM-DD, UTC). Returns compact summaries; call "
        "get_activity for full detail on one activity. Read-only."
    ),
    annotations=READ_ONLY,
)
async def list_activities(
    limit: int = 30,
    activity_type: str | None = None,
    after_date: str | None = None,
    before_date: str | None = None,
) -> dict[str, Any]:
    client = _get_client()
    limit = max(1, min(int(limit), 200))
    after = _parse_date(after_date, "after_date")
    before = _parse_date(before_date, "before_date")

    collected: list[Any] = []
    per_page = min(limit, 50)
    page = 1
    while len(collected) < limit:
        batch = await client.list_activities(
            after=after,
            before=before,
            type_=activity_type,
            page=page,
            per_page=per_page,
        )
        if not batch:
            break
        collected.extend(batch)
        if len(batch) < per_page:
            break
        page += 1
        if page > 10:  # safety cap: never burn the rate budget unboundedly
            break

    return {
        "count": len(collected),
        "activities": [transforms.shape_activity(a) for a in collected[:limit]],
    }


@mcp.tool(
    name="get_activity",
    description=(
        "Get full details for one Strava activity by numeric id: name, sport "
        "type, distance, times, speed, heart rate, elevation, description. "
        "Read-only."
    ),
    annotations=READ_ONLY,
)
async def get_activity(activity_id: int) -> dict[str, Any]:
    client = _get_client()
    raw = await client.get_activity(int(activity_id))
    return transforms.shape_activity(raw)


@mcp.tool(
    name="get_activity_streams",
    description=(
        "Get summary statistics (points, min, max, mean) plus a downsampled "
        "series for one or more data streams of an activity — useful for pace, "
        "heart rate, altitude, cadence, power analysis. stream_types is a "
        "comma-separated list from: time, distance, latlng, altitude, "
        "enhanced_altitude, velocity_smooth, velocity, enhanced_velocity, "
        "heartrate, cadence, watts, temp, moving, calories, grade_smooth, "
        "smooth_grade. max_points caps each sampled series (10-1000, default "
        "200); latlng summaries contain a point count only, no coordinates. "
        "Read-only."
    ),
    annotations=READ_ONLY,
)
async def get_activity_streams(
    activity_id: int,
    stream_types: str = "time,distance,velocity_smooth,heartrate,altitude",
    max_points: int = 200,
) -> dict[str, Any]:
    client = _get_client()
    requested = [t.strip() for t in str(stream_types).split(",") if t.strip()]
    if not requested:
        raise ValueError("stream_types must not be empty")
    unknown = [t for t in requested if t not in transforms.ALLOWED_STREAM_KEYS]
    if unknown:
        raise ValueError(
            f"Unknown stream type(s): {', '.join(unknown)}. Allowed: "
            f"{', '.join(sorted(transforms.ALLOWED_STREAM_KEYS))}"
        )
    max_points = max(10, min(int(max_points), 1000))
    raw = await client.get_activity_streams(int(activity_id), requested)
    return transforms.summarize_streams(raw, max_points=max_points)