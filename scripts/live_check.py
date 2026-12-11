"""Manual live smoke check — makes ONE real API call.

Run sparingly: every call counts against the Strava app's rate limits.
Never part of the automated test suite. Usage:

    PYTHONPATH=src python scripts/live_check.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from strava_mcp.auth import TokenManager  # noqa: E402
from strava_mcp.client import StravaClient  # noqa: E402
from strava_mcp.config import Config  # noqa: E402


async def main() -> int:
    config = Config.from_env()
    client = StravaClient(TokenManager(config), config.base_url)
    try:
        athlete = await client.get_athlete()
        print(
            "OK — authenticated as:",
            f"{athlete.get('firstname', '')} {athlete.get('lastname', '')}".strip(),
        )
        rl = client.last_rate_limit
        if rl is not None:
            print(
                f"rate limit (15 min): usage {rl.usage_short}/{rl.limit_short}, "
                f"daily: {rl.usage_long}/{rl.limit_long}"
            )
        return 0
    finally:
        await client.aclose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))