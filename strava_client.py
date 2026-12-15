"""Strava REST access through Hermes-managed OAuth.

Every call goes through Hermes' ``credentialed_provider_request`` using the
``strava`` OAuth entry declared under ``oauth:`` in ``plugin.yaml`` (signed in
with ``hermes auth add strava:strava``). Hermes attaches the bearer for the
declared hosts only, refreshes the grant before it expires and rotates
Strava's single-use refresh token itself — this module never sees, stores or
refreshes a token (catalog rule 11; ADR-0007).

The ``hermes_cli`` imports are lazy so this module still imports (and the
offline tests still run) outside a running Hermes.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlencode

#: The ``oauth:`` entry id declared in ``plugin.yaml``. Hermes attaches the
#: bearer only for that entry's declared hosts (www.strava.com).
PROVIDER_ID = "strava"

#: Strava REST API base URL, verified working 2026-12. Strava has announced a
#: migration to api-v3.strava.com (2027-01-04); tracked in docs/STATUS.md.
STRAVA_API_BASE = "https://www.strava.com/api/v3"

REQUEST_TIMEOUT_SECONDS = 30.0


class StravaAPIError(RuntimeError):
    """A Strava API call returned a non-success HTTP status (or never completed)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"Strava API error {status}: {message}" if status else message)
        self.status = status


class StravaAuthRequired(RuntimeError):
    """The Strava sign-in is missing, revoked, or its OAuth client is misconfigured."""


class RateLimitedError(RuntimeError):
    """Strava returned HTTP 429."""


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
    def parse(cls, headers: Mapping[str, str]) -> "RateLimitInfo | None":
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


def _hermes_error_types() -> tuple[type[BaseException], type[BaseException]]:
    """``(ProviderNotSignedIn, AuthError)`` — lazy so the module imports offline."""
    from hermes_cli.auth_constants import AuthError
    from hermes_cli.plugin_provider_requests import ProviderNotSignedIn

    return ProviderNotSignedIn, AuthError


def _auth_error_message(exc: BaseException) -> str:
    """Map an ``AuthError`` code onto an actionable message. Never echoes secrets."""
    code = str(getattr(exc, "code", "") or "")
    messages = {
        "oauth_client_id_missing": (
            "STRAVA_CLIENT_ID is not set for this Hermes profile. Add it to the "
            "profile's .env (secret scope), then run `hermes auth add strava:strava`."
        ),
        "oauth_client_secret_missing": (
            "STRAVA_CLIENT_SECRET is not set for this Hermes profile. Add it to the "
            "profile's .env (secret scope), then run `hermes auth add strava:strava`."
        ),
        "invalid_client": (
            "Strava rejected the OAuth client credentials. Check STRAVA_CLIENT_ID/"
            "STRAVA_CLIENT_SECRET against https://www.strava.com/settings/api "
            "(and that `localhost` is the app's Authorization Callback Domain)."
        ),
        "unauthorized_client": (
            "Strava does not allow this OAuth client for the authorization flow. "
            "Check the app's settings at https://www.strava.com/settings/api."
        ),
        "invalid_scope": (
            "Strava rejected the requested scopes (read, activity:read_all). "
            "Check the app at https://www.strava.com/settings/api, then re-sign in "
            "with `hermes auth add strava:strava`."
        ),
        "oauth_refresh_failed": (
            "Strava token refresh failed (network or server error). Try again later."
        ),
    }
    if code in messages:
        return messages[code]
    detail = str(exc).strip()
    if code and code not in detail:
        detail = f"{detail} [{code}]" if detail else code
    return (
        f"Strava sign-in error ({detail or 'unknown error'}). "
        "Run `hermes auth add strava:strava` to sign in again."
    )


def _error_message(resp: Any) -> str:
    """Sanitized error text from a ProviderResponse (Strava's ``message`` field first)."""
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            message = payload.get("message")
            if isinstance(message, str) and message:
                return message[:300]
    except (ValueError, TypeError):
        pass
    text = (resp.text or "").strip().replace("\n", " ")
    return text[:300] if text else f"HTTP {resp.status}"


class StravaClient:
    """Read-only Strava REST client.

    Credentials are entirely Hermes-managed: ``request`` delegates to
    ``credentialed_provider_request`` and never touches a token itself. There
    is no refresh step, no token cache and no state directory — the grant lives
    in the active profile's ``auth.json`` and Hermes owns its lifecycle.
    """

    def __init__(
        self,
        base_url: str = STRAVA_API_BASE,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.last_rate_limit: RateLimitInfo | None = None

    def request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        if params:
            url = f"{url}?{urlencode(params)}"
        ProviderNotSignedIn, AuthError = _hermes_error_types()
        try:
            from hermes_cli.plugin_provider_requests import credentialed_provider_request

            resp = credentialed_provider_request(PROVIDER_ID, "GET", url, timeout=self.timeout)
        except ProviderNotSignedIn as exc:
            # Hermes' own message names `hermes auth add strava:strava`.
            raise StravaAuthRequired(str(exc)) from None
        except AuthError as exc:
            raise StravaAuthRequired(_auth_error_message(exc)) from None
        except PermissionError as exc:
            # Host allowlist or caller attribution refused the request — a
            # configuration or plugin bug, never something a retry fixes.
            raise StravaAPIError(0, f"credential request refused ({exc})") from None

        self.last_rate_limit = RateLimitInfo.parse(resp.headers)
        status = int(resp.status)
        if status == 429:
            wait = seconds_until_next_quarter_hour()
            raise RateLimitedError(
                "Strava rate limit exceeded (HTTP 429). The 15-minute window resets "
                f"at the next quarter-hour boundary (~{wait}s from now); the daily "
                "limit resets at midnight UTC. Reduce request volume and retry later."
            )
        if status == 401:
            raise StravaAuthRequired(
                "Strava rejected the access token (HTTP 401): the grant was revoked "
                "or deauthorized. Run `hermes auth add strava:strava` to sign in again."
            )
        if status >= 400:
            raise StravaAPIError(status, _error_message(resp))
        return resp.json()

    # -- Convenience endpoints (same surface as the pre-conversion client) ----

    def get_athlete(self) -> dict:
        return self.request("/athlete")

    def get_athlete_stats(self, athlete_id: int) -> dict:
        return self.request(f"/athletes/{athlete_id}/stats")

    def list_activities(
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
        result = self.request("/activities", params=params)
        return result if isinstance(result, list) else []

    def get_activity(self, activity_id: int) -> dict:
        return self.request(f"/activities/{activity_id}")

    def get_activity_streams(self, activity_id: int, keys: list[str]) -> Any:
        params: dict[str, Any] = {"key_by_type": "true", "keys": ",".join(keys)}
        return self.request(f"/activities/{activity_id}/streams", params=params)