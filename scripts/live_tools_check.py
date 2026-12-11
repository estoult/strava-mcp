"""Live end-to-end verification of the MCP tool functions against real Strava.

Manual, opt-in — each run consumes a handful of read requests against the app's
rate budget. Credentials are read from the workshop's StravaAPI.txt (outside the
repo); nothing secret is printed.

Usage:  PYTHONPATH=src python scripts/live_tools_check.py
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys


def load_credentials() -> None:
    """Pull credentials from the local workshop doc into env vars (never printed)."""
    here = os.path.dirname(os.path.abspath(__file__))
    doc = os.path.join(os.path.dirname(here), "..", "StravaAPI.txt")
    # Fall back to the workshop root location used on the dev machines.
    candidates = [
        doc,
        r"C:\Users\Estoult\Documents\Projects\VC Projects\StravaMCPWorkshop\StravaAPI.txt",
    ]
    for path in candidates:
        if os.path.isfile(path):
            break
    else:
        raise SystemExit("StravaAPI.txt not found; set STRAVA_CLIENT_ID/SECRET/REFRESH_TOKEN manually")
    if not os.environ.get("STRAVA_CLIENT_ID"):
        text = open(path, encoding="utf-8").read()

        def field(pattern: str) -> str:
            match = re.search(pattern, text)
            if match is None:
                raise SystemExit(f"could not parse {pattern!r} from StravaAPI.txt")
            return match.group(1)

        os.environ["STRAVA_CLIENT_ID"] = field(r"Client ID:\s*(\S+)")
        os.environ["STRAVA_CLIENT_SECRET"] = field(r"Client Secret:\s*(\S+)")
        os.environ["STRAVA_REFRESH_TOKEN"] = field(r"refresh token:\s*(\S+)")


async def main() -> None:
    load_credentials()
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    import strava_mcp.server as srv

    profile = await srv.get_athlete_profile()
    print("PROFILE:", json.dumps(profile, ensure_ascii=False)[:400])

    activities = await srv.list_activities(limit=10)
    print("ACTIVITIES count:", activities["count"])
    for a in activities["activities"][:5]:
        print(
            "  -", a.get("start_date_local"), "|", a.get("sport_type"), "|",
            a.get("name"), "|", a.get("distance_km"), "km |", a.get("moving_time_human"),
        )

    if activities["activities"]:
        activity_id = activities["activities"][0]["id"]
        detail = await srv.get_activity(activity_id)
        print("DETAIL fields:", sorted(detail.keys()))
        streams = await srv.get_activity_streams(
            activity_id,
            stream_types="time,distance,heartrate,altitude,velocity_smooth",
            max_points=50,
        )
        for stream_type, entry in streams["streams"].items():
            summary = {k: v for k, v in entry.items() if k != "sampled_series"}
            print(f"  STREAM {stream_type}: {summary} sampled={'sampled_series' in entry}")

    stats = await srv.get_athlete_stats()
    print("STATS:", json.dumps(stats, ensure_ascii=False)[:500])

    client = srv._client
    if client is not None and client.last_rate_limit is not None:
        rl = client.last_rate_limit
        print(
            f"RATE LIMIT after run: 15m {rl.usage_short}/{rl.limit_short} | "
            f"day {rl.usage_long}/{rl.limit_long} | "
            f"read 15m {rl.read_usage_short}/{rl.read_limit_short} | "
            f"read day {rl.read_usage_long}/{rl.read_limit_long}"
        )


if __name__ == "__main__":
    asyncio.run(main())