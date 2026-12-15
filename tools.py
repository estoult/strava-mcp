"""Agent tools for read-only Strava data.

Five read-only tools registered through ``ctx.register_tool``. Handlers are
thin: parse/validate arguments -> StravaClient -> transforms. Failures come
back as ``{"error": ...}`` JSON (never a traceback), with the sign-in command
named whenever the problem is the Strava grant; a ``KeyboardInterrupt`` stays
a real interrupt.
"""

from __future__ import annotations

import calendar
import json
import logging
from datetime import datetime, timezone
from typing import Any

from . import transforms
from .strava_client import (
    RateLimitedError,
    StravaAPIError,
    StravaAuthRequired,
    StravaClient,
)

logger = logging.getLogger(__name__)
TOOLSET = "strava"
EMOJI = "🏃"

_client: StravaClient | None = None


def _get_client() -> StravaClient:
    """Lazily build the singleton client (no configuration to read: Hermes
    owns the credential, the client only names the API base)."""
    global _client
    if _client is None:
        _client = StravaClient()
    return _client


def _json_result(value: Any) -> str:
    return json.dumps({"result": value}, ensure_ascii=False)


def _json_error(message: str) -> str:
    return json.dumps({"error": message}, ensure_ascii=False)


def _auth_hint() -> str:
    return "If this profile has no usable Strava sign-in, run `hermes auth add strava:strava`."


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


# -- Schemas ------------------------------------------------------------------

GET_ATHLETE_PROFILE_SCHEMA = {
    "name": "strava_get_athlete_profile",
    "description": (
        "Get the authenticated Strava athlete's profile: name, location, "
        "FTP, weight. Read-only."
    ),
    "parameters": {"type": "object", "properties": {}, "required": []},
}

GET_ATHLETE_STATS_SCHEMA = {
    "name": "strava_get_athlete_stats",
    "description": (
        "Get the athlete's year-to-date and all-time training totals per sport "
        "(distance, moving time, elevation gain). Read-only."
    ),
    "parameters": {"type": "object", "properties": {}, "required": []},
}

LIST_ACTIVITIES_SCHEMA = {
    "name": "strava_list_activities",
    "description": (
        "List recent Strava activities, newest first. Optional filters: "
        "activity_type (e.g. 'Run', 'Ride', 'Swim'), after_date and before_date "
        "as ISO dates (YYYY-MM-DD, UTC). Returns compact summaries; call "
        "strava_get_activity for full detail on one activity. Read-only."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Maximum activities to return (1-200, default 30).",
                "default": 30,
            },
            "activity_type": {
                "type": "string",
                "description": "Optional Strava sport type filter, e.g. 'Run', 'Ride', 'Swim'.",
            },
            "after_date": {
                "type": "string",
                "description": "Optional ISO date (YYYY-MM-DD, UTC): only activities after this date.",
            },
            "before_date": {
                "type": "string",
                "description": "Optional ISO date (YYYY-MM-DD, UTC): only activities before this date.",
            },
        },
        "required": [],
    },
}

GET_ACTIVITY_SCHEMA = {
    "name": "strava_get_activity",
    "description": (
        "Get full details for one Strava activity by numeric id: name, sport "
        "type, distance, times, speed, heart rate, elevation, description. "
        "Read-only."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "activity_id": {
                "type": "integer",
                "description": "Numeric Strava activity id (from strava_list_activities).",
            },
        },
        "required": ["activity_id"],
    },
}

GET_ACTIVITY_STREAMS_SCHEMA = {
    "name": "strava_get_activity_streams",
    "description": (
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
    "parameters": {
        "type": "object",
        "properties": {
            "activity_id": {
                "type": "integer",
                "description": "Numeric Strava activity id (from strava_list_activities).",
            },
            "stream_types": {
                "type": "string",
                "description": "Comma-separated stream types to summarize.",
                "default": "time,distance,velocity_smooth,heartrate,altitude",
            },
            "max_points": {
                "type": "integer",
                "description": "Cap per sampled series (10-1000, default 200).",
                "default": 200,
            },
        },
        "required": ["activity_id"],
    },
}

ALL_SCHEMAS = (
    GET_ATHLETE_PROFILE_SCHEMA,
    GET_ATHLETE_STATS_SCHEMA,
    LIST_ACTIVITIES_SCHEMA,
    GET_ACTIVITY_SCHEMA,
    GET_ACTIVITY_STREAMS_SCHEMA,
)


# -- Handlers -----------------------------------------------------------------


def _handle_get_athlete_profile(args: dict, **kwargs) -> str:
    try:
        raw = _get_client().get_athlete()
        return _json_result(transforms.shape_athlete(raw))
    except StravaAuthRequired as exc:
        return _json_error(str(exc))
    except (StravaAPIError, RateLimitedError) as exc:
        return _json_error(str(exc))
    except (Exception, SystemExit) as exc:
        logger.error("strava_get_athlete_profile failed (%s)", type(exc).__name__)
        return _json_error(
            f"Could not read the Strava profile ({type(exc).__name__}). {_auth_hint()}"
        )


def _handle_get_athlete_stats(args: dict, **kwargs) -> str:
    try:
        client = _get_client()
        profile = client.get_athlete()
        athlete_id = profile.get("id") if isinstance(profile, dict) else None
        if athlete_id is None:
            raise StravaAPIError(
                0, "Strava profile response did not include an athlete id."
            )
        raw = client.get_athlete_stats(int(athlete_id))
        return _json_result(transforms.shape_stats(raw))
    except StravaAuthRequired as exc:
        return _json_error(str(exc))
    except (StravaAPIError, RateLimitedError) as exc:
        return _json_error(str(exc))
    except (Exception, SystemExit) as exc:
        logger.error("strava_get_athlete_stats failed (%s)", type(exc).__name__)
        return _json_error(
            f"Could not read the Strava training stats ({type(exc).__name__}). {_auth_hint()}"
        )


def _handle_list_activities(args: dict, **kwargs) -> str:
    try:
        limit = max(1, min(int(args.get("limit", 30)), 200))
        activity_type = args.get("activity_type") or None
        after = _parse_date(args.get("after_date"), "after_date")
        before = _parse_date(args.get("before_date"), "before_date")

        client = _get_client()
        collected: list[Any] = []
        per_page = min(limit, 50)
        page = 1
        while len(collected) < limit:
            batch = client.list_activities(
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

        return _json_result(
            {
                "count": len(collected),
                "activities": [transforms.shape_activity(a) for a in collected[:limit]],
            }
        )
    except ValueError as exc:
        return _json_error(str(exc))  # bad filter value — actionable as-is
    except StravaAuthRequired as exc:
        return _json_error(str(exc))
    except (StravaAPIError, RateLimitedError) as exc:
        return _json_error(str(exc))
    except (Exception, SystemExit) as exc:
        logger.error("strava_list_activities failed (%s)", type(exc).__name__)
        return _json_error(
            f"Could not list Strava activities ({type(exc).__name__}). {_auth_hint()}"
        )


def _handle_get_activity(args: dict, **kwargs) -> str:
    try:
        raw = _get_client().get_activity(int(args.get("activity_id")))
        return _json_result(transforms.shape_activity(raw))
    except (ValueError, TypeError):
        return _json_error(
            f"activity_id must be an integer, got {args.get('activity_id')!r}"
        )
    except StravaAuthRequired as exc:
        return _json_error(str(exc))
    except (StravaAPIError, RateLimitedError) as exc:
        return _json_error(str(exc))
    except (Exception, SystemExit) as exc:
        logger.error("strava_get_activity failed (%s)", type(exc).__name__)
        return _json_error(
            f"Could not read the Strava activity ({type(exc).__name__}). {_auth_hint()}"
        )


def _handle_get_activity_streams(args: dict, **kwargs) -> str:
    try:
        activity_id = args.get("activity_id")
        try:
            activity_id = int(activity_id)
        except (ValueError, TypeError):
            raise ValueError(
                f"activity_id must be an integer, got {activity_id!r}"
            ) from None
        requested = [
            t.strip()
            for t in str(
                args.get("stream_types") or "time,distance,velocity_smooth,heartrate,altitude"
            ).split(",")
            if t.strip()
        ]
        if not requested:
            raise ValueError("stream_types must not be empty")
        unknown = [t for t in requested if t not in transforms.ALLOWED_STREAM_KEYS]
        if unknown:
            raise ValueError(
                f"Unknown stream type(s): {', '.join(unknown)}. Allowed: "
                f"{', '.join(sorted(transforms.ALLOWED_STREAM_KEYS))}"
            )
        try:
            max_points = max(10, min(int(args.get("max_points", 200)), 1000))
        except (ValueError, TypeError):
            raise ValueError(
                f"max_points must be an integer, got {args.get('max_points')!r}"
            ) from None

        raw = _get_client().get_activity_streams(activity_id, requested)
        return _json_result(transforms.summarize_streams(raw, max_points=max_points))
    except ValueError as exc:
        return _json_error(str(exc))
    except StravaAuthRequired as exc:
        return _json_error(str(exc))
    except (StravaAPIError, RateLimitedError) as exc:
        return _json_error(str(exc))
    except (Exception, SystemExit) as exc:
        logger.error("strava_get_activity_streams failed (%s)", type(exc).__name__)
        return _json_error(
            f"Could not read the Strava streams ({type(exc).__name__}). {_auth_hint()}"
        )


_HANDLERS = {
    schema["name"]: handler
    for schema, handler in (
        (GET_ATHLETE_PROFILE_SCHEMA, _handle_get_athlete_profile),
        (GET_ATHLETE_STATS_SCHEMA, _handle_get_athlete_stats),
        (LIST_ACTIVITIES_SCHEMA, _handle_list_activities),
        (GET_ACTIVITY_SCHEMA, _handle_get_activity),
        (GET_ACTIVITY_STREAMS_SCHEMA, _handle_get_activity_streams),
    )
}


def register_tools(ctx) -> None:
    for schema in ALL_SCHEMAS:
        ctx.register_tool(
            name=schema["name"],
            toolset=TOOLSET,
            schema=schema,
            handler=_HANDLERS[schema["name"]],
            emoji=EMOJI,
        )