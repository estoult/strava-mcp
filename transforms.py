"""Pure shaping functions: Strava payloads -> compact, LLM-friendly dicts.

No I/O, no globals — everything here is unit-testable in isolation.
See docs/decisions/0004-tool-surface.md for the output philosophy.
"""

from __future__ import annotations

import math
from typing import Any

M_TO_KM = 1 / 1000
MS_TO_KMH = 3.6

#: Stream keys accepted by get_activity_streams (conservative Strava set).
ALLOWED_STREAM_KEYS = {
    "time",
    "distance",
    "latlng",
    "altitude",
    "enhanced_altitude",
    "velocity_smooth",
    "velocity",
    "enhanced_velocity",
    "heartrate",
    "cadence",
    "watts",
    "temp",
    "moving",
    "calories",
    "grade_smooth",
    "smooth_grade",
}

#: Streams whose values are cumulative (each point is the running total up to
#: that point). For these the meaningful aggregate is the final value, NOT a
#: sum — summing a cumulative series double-counts. ``total`` = last value.
#: ``time`` = seconds since start, ``distance``/``calories`` = running totals.
_CUMULATIVE_STREAMS = {"time", "distance", "calories"}

_DESCRIPTION_LIMIT = 200


def _round(value: float, digits: int = 2) -> float:
    return round(value, digits)


def format_duration(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def _trim_description(text: Any) -> str:
    text = str(text).strip()
    if len(text) <= _DESCRIPTION_LIMIT:
        return text
    return text[:_DESCRIPTION_LIMIT].rstrip() + "…"


def shape_activity(raw: dict) -> dict:
    """Compact summary of an activity object (list entry or detail response)."""
    out: dict[str, Any] = {}

    for key in (
        "id",
        "name",
        "sport_type",
        "start_date_local",
        "trainer",
        "commute",
        "kudos_count",
        "athlete_count",
        "comment_count",
        "average_cadence",
        "average_watts",
        "max_watts",
        "device_watts",
        "gear_id",
        "visibility",
    ):
        value = raw.get(key)
        if value is not None:
            out[key] = value

    if raw.get("distance") is not None:
        out["distance_km"] = _round(raw["distance"] * M_TO_KM)
    for key in ("moving_time", "elapsed_time"):
        value = raw.get(key)
        if value is not None:
            out[f"{key}_s"] = int(value)
            out[f"{key}_human"] = format_duration(value)
    if raw.get("elevation_gain") is not None:
        out["elevation_gain_m"] = _round(raw["elevation_gain"], 1)
    if raw.get("average_speed") is not None:
        out["average_speed_kmh"] = _round(raw["average_speed"] * MS_TO_KMH, 1)
    if raw.get("max_speed") is not None:
        out["max_speed_kmh"] = _round(raw["max_speed"] * MS_TO_KMH, 1)
    if raw.get("average_heartrate") is not None:
        out["average_heartrate"] = _round(raw["average_heartrate"], 1)
    if raw.get("max_heartrate") is not None:
        out["max_heartrate"] = raw["max_heartrate"]
    if raw.get("calories") is not None:
        out["calories"] = raw["calories"]
    description = raw.get("description")
    if description:
        out["description"] = _trim_description(description)
    return out


def shape_athlete(raw: dict) -> dict:
    out: dict[str, Any] = {}
    for key in (
        "id",
        "username",
        "city",
        "state",
        "country",
        "athlete_type",
        "ftp",
        "weight",
        "summit",
    ):
        value = raw.get(key)
        if value is not None:
            out[key] = value
    name = " ".join(
        part for part in (raw.get("firstname"), raw.get("lastname")) if part
    ).strip()
    if name:
        out["name"] = name
    return out


def _shape_totals(totals: dict) -> dict:
    out: dict[str, Any] = {}
    if totals.get("count") is not None:
        out["count"] = int(totals["count"])
    if totals.get("distance") is not None:
        out["distance_km"] = _round(totals["distance"] * M_TO_KM, 1)
    if totals.get("moving_time") is not None:
        out["moving_time_s"] = int(totals["moving_time"])
        out["moving_time_human"] = format_duration(totals["moving_time"])
    if totals.get("elapsed_time") is not None:
        out["elapsed_time_s"] = int(totals["elapsed_time"])
    if totals.get("elevation_gain") is not None:
        out["elevation_gain_m"] = _round(totals["elevation_gain"], 1)
    return out


def shape_stats(raw: dict) -> dict:
    """Shape /athletes/{id}/stats: {'ytd': {'run': {...}}, 'all': {...}}."""
    out: dict[str, dict[str, Any]] = {}
    for key, totals in raw.items():
        if not key.endswith("_totals") or not isinstance(totals, dict):
            continue
        stem = key[: -len("_totals")]
        parts = stem.split("_", 1)
        if len(parts) != 2:
            continue
        period, sport = parts
        shaped = _shape_totals(totals)
        if shaped:
            out.setdefault(period, {})[sport] = shaped
    return out


def _summarize_series(values: list, stream_type: str) -> dict:
    clean = [
        v
        for v in values
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    ]
    if not clean:
        return {"points": len(values)}
    if isinstance(clean[0], (list, tuple)):  # latlng-style pairs
        return {"points": len(clean)}
    stats: dict[str, Any] = {
        "points": len(clean),
        "min": _round(min(clean)),
        "max": _round(max(clean)),
        "mean": _round(sum(clean) / len(clean)),
    }
    if stream_type in _CUMULATIVE_STREAMS:
        # Cumulative stream: the running total at the end is the real aggregate.
        stats["total"] = _round(clean[-1])
    return stats


def _downsample(values: list, max_points: int) -> list:
    n = len(values)
    if n <= max_points:
        return values
    stride = math.ceil(n / max_points)
    sampled = values[::stride]
    if sampled[-1] != values[-1]:
        sampled.append(values[-1])
    return sampled


def _extract_data(entries: Any) -> tuple[list, int | None]:
    """Extract (data, original_size) from either key_by_type or list payloads.

    - key_by_type=true: each value is a dict ``{"data": [...], "original_size": N, ...}``.
    - plain list: ``[{"data": [...], "type": ..., "original_size": N}, ...]``.
    """
    if isinstance(entries, dict):
        data = entries.get("data")
        if isinstance(data, list):
            return data, entries.get("original_size")
    elif isinstance(entries, list) and entries and isinstance(entries[0], dict):
        first = entries[0]
        data = first.get("data")
        if isinstance(data, list):
            return data, first.get("original_size")
    return [], None


def summarize_streams(payload: Any, max_points: int = 200) -> dict:
    """Summarize activity streams (dict from key_by_type=true, or plain list).

    Returns per-key statistics plus a downsampled ``sampled_series`` when the
    raw series is longer than ``max_points``.
    """
    out: dict[str, Any] = {"streams": {}, "max_points_per_series": max_points}

    if isinstance(payload, dict):
        for stream_type, entries in payload.items():
            data, original_size = _extract_data(entries)
            entry = _summarize_series(data, str(stream_type))
            entry["original_size"] = (
                original_size if original_size is not None else len(data)
            )
            if len(data) > max_points:
                entry["sampled_series"] = _downsample(data, max_points)
            out["streams"][str(stream_type)] = entry
    elif isinstance(payload, list):
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            stream_type = str(entry.get("type", "unknown"))
            data = entry.get("data")
            if not isinstance(data, list):
                continue
            item = _summarize_series(data, stream_type)
            item["original_size"] = entry.get("original_size", len(data))
            if len(data) > max_points:
                item["sampled_series"] = _downsample(data, max_points)
            out["streams"][stream_type] = item

    return out