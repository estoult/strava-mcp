"""Thin Strava REST client: auth header injection, 401 refresh-and-retry,
429 detection, and rate-limit header parsing. No business logic here —
shaping lives in transforms.py.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from .auth import TokenManager


class StravaAPIError(RuntimeError):
    """Non-success HTTP response from the Strava API."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"Strava API error {status}: {message}")
        self.status = status


class RateLimitedError(RuntimeError):
    """Strava returned HTTP 429."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class RateLimitInfo:
    limit_short: int | None = None  # 15-minute limit
    usage_short: int | None = None  # 15-minute usage
    limit_long: int | None = None  # daily limit
    usage_long: int | None = None  # daily usage
    # Read ("non-upload") endpoints have a tighter budget (100/15 min, 1000/day
    # by default) — this is the constraint that actually binds a read-only tool.
    read_limit_short: int | None = None
    read_usage_short: int | None = None
    read_limit_long: int | None = None
    read_usage_long: int | None = None

    @classmethod
    def parse(cls, headers: httpx.Headers) -> "RateLimitInfo | None":
        def pair(name: str) -> tuple[int | None, int | None]:
            raw = headers.get(name)
            if not raw:
                return None, None
            parts = [p.strip() for p in raw.split(",")]
            if len(parts) != 2:
                return None, None
            try:
                return int(parts[0]), int(parts[1])
            except ValueError:
                return None, None

        limit_short, limit_long = pair("X-RateLimit-Limit")
        usage_short, usage_long = pair("X-RateLimit-Usage")
        read_limit_short, read_limit_long = pair("X-ReadRateLimit-Limit")
        read_usage_short, read_usage_long = pair("X-ReadRateLimit-Usage")
        if all(
            value is None
            for value in (
                limit_short, limit_long, usage_short, usage_long,
                read_limit_short, read_limit_long, read_usage_short, read_usage_long,
            )
        ):
            return None
        return cls(
            limit_short=limit_short,
            usage_short=usage_short,
            limit_long=limit_long,
            usage_long=usage_long,
            read_limit_short=read_limit_short,
            read_usage_short=read_usage_short,
            read_limit_long=read_limit_long,
            read_usage_long=read_usage_long,
        )


def seconds_until_next_quarter_hour(now: float | None = None) -> int:
    """Strava's 15-minute windows reset at natural quarter-hour (epoch) boundaries."""
    now = time.time() if now is None else now
    remainder = now % 900
    return int(900 - remainder) + 1  # +1s so we are safely past the boundary


def _error_message(resp: httpx.Response) -> str:
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            message = payload.get("message")
            if isinstance(message, str) and message:
                return message[:300]
    except (ValueError, TypeError):
        pass
    text = (resp.text or "").strip().replace("\n", " ")
    return text[:300] if text else f"HTTP {resp.status_code}"


class StravaClient:
    def __init__(
        self,
        tokens: TokenManager,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.tokens = tokens
        self.base_url = base_url.rstrip("/")
        self._http = httpx.AsyncClient(
            base_url=self.base_url, transport=transport, timeout=timeout
        )
        self.last_rate_limit: RateLimitInfo | None = None

    async def aclose(self) -> None:
        await self._http.aclose()

    async def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        _auth_retried: bool = False,
    ) -> Any:
        token = await self.tokens.get_access_token()
        headers = {"Authorization": f"Bearer {token}"}
        try:
            resp = await self._http.request(method, path, params=params, headers=headers)
        except httpx.HTTPError as exc:
            raise StravaAPIError(
                0, f"network failure ({exc.__class__.__name__})"
            ) from exc

        self.last_rate_limit = RateLimitInfo.parse(resp.headers)

        if resp.status_code == 401 and not _auth_retried:
            # Access token died mid-flight (e.g. revoked or clock skew):
            # force one refresh, then retry exactly once.
            await self.tokens.get_access_token(force_refresh=True)
            return await self.request(method, path, params=params, _auth_retried=True)

        if resp.status_code == 429:
            wait = seconds_until_next_quarter_hour()
            raise RateLimitedError(
                "Strava rate limit exceeded (HTTP 429). The 15-minute window resets "
                f"at the next quarter-hour boundary (~{wait}s from now); the daily "
                "limit resets at midnight UTC. Reduce request volume and retry later."
            )

        if resp.status_code >= 400:
            raise StravaAPIError(resp.status_code, _error_message(resp))

        return resp.json()

    # -- Convenience endpoints (MVP surface) ----------------------------------

    async def get_athlete(self) -> dict:
        return await self.request("GET", "/athlete")

    async def get_athlete_stats(self, athlete_id: int) -> dict:
        return await self.request("GET", f"/athletes/{athlete_id}/stats")

    async def list_activities(
        self,
        *,
        after: int | None = None,
        before: int | None = None,
        type_: str | None = None,
        page: int = 1,
        per_page: int = 50,
    ) -> list:
        params: dict[str, Any] = {"page": page, "per_page": per_page}
        if after is not None:
            params["after"] = after
        if before is not None:
            params["before"] = before
        if type_:
            params["type"] = type_
        result = await self.request("GET", "/activities", params=params)
        return result if isinstance(result, list) else []

    async def get_activity(self, activity_id: int) -> dict:
        return await self.request("GET", f"/activities/{activity_id}")

    async def get_activity_streams(self, activity_id: int, keys: list[str]) -> Any:
        params: dict[str, Any] = {"key_by_type": "true", "keys": ",".join(keys)}
        return await self.request(
            "GET", f"/activities/{activity_id}/streams", params=params
        )