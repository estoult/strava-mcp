"""OAuth2 token lifecycle for Strava.

Strava specifics (verified — see docs/api-notes.md):
- access tokens expire after 6 hours;
- the refresh token ROTATES on every successful token request, so the newest one
  from each response must be persisted immediately;
- ``invalid_grant`` means the refresh token was revoked/expired → re-authorize.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from .config import Config

#: Refresh proactively when less than this many seconds of validity remain.
REFRESH_MARGIN_SECONDS = 300


class StravaAuthError(RuntimeError):
    """Authentication/authorization failure with an actionable message."""


@dataclass(frozen=True)
class TokenBundle:
    access_token: str
    expires_at: int  # unix epoch seconds
    refresh_token: str
    updated_at: int  # unix epoch seconds


class TokenStore:
    """JSON persistence for the token bundle, with best-effort 0600 permissions.

    A missing or corrupt file is treated as "no cache" — never an error, and the
    file contents are never surfaced in logs or exceptions.
    """

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> TokenBundle | None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return None
        try:
            return TokenBundle(
                access_token=str(raw["access_token"]),
                expires_at=int(raw["expires_at"]),
                refresh_token=str(raw["refresh_token"]),
                updated_at=int(raw.get("updated_at", 0)),
            )
        except (KeyError, TypeError, ValueError):
            return None

    def save(self, bundle: TokenBundle) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "access_token": bundle.access_token,
            "expires_at": bundle.expires_at,
            "refresh_token": bundle.refresh_token,
            "updated_at": bundle.updated_at,
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass  # platform without meaningful POSIX permission semantics
        tmp.replace(self.path)


class TokenManager:
    """Returns valid access tokens, refreshing and rotating as needed."""

    def __init__(self, config: Config, client: httpx.AsyncClient | None = None) -> None:
        self.config = config
        self.store = TokenStore(config.state_dir / "tokens.json")
        self._client = client
        self._lock = asyncio.Lock()

    async def get_access_token(self, force_refresh: bool = False) -> str:
        async with self._lock:
            cached = self.store.load()
            now = int(time.time())
            if (
                not force_refresh
                and cached is not None
                and cached.expires_at - now > REFRESH_MARGIN_SECONDS
            ):
                return cached.access_token

            refresh_token = (
                cached.refresh_token if cached else self.config.bootstrap_refresh_token
            )
            if not refresh_token:
                raise StravaAuthError(
                    "No Strava refresh token available. Set STRAVA_REFRESH_TOKEN once "
                    "(see docs/development.md) or re-authorize the Strava app."
                )
            bundle = await self._refresh(refresh_token)
            self.store.save(bundle)
            return bundle.access_token

    async def _refresh(self, refresh_token: str) -> TokenBundle:
        data = {
            "client_id": self.config.client_id,
            "client_secret": self.config.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=30.0)
        try:
            try:
                resp = await client.post(self.config.token_url, data=data)
            except httpx.HTTPError as exc:
                raise StravaAuthError(
                    "Network error while refreshing the Strava token "
                    f"({exc.__class__.__name__}). Check connectivity and retry."
                ) from exc
        finally:
            if owns_client:
                await client.aclose()

        if resp.status_code == 400:
            raise StravaAuthError(
                "Strava rejected the refresh token (invalid_grant): it was revoked or "
                "has expired. Re-run the one-time browser authorization described in "
                "docs/development.md, then update STRAVA_REFRESH_TOKEN."
            )
        if resp.status_code != 200:
            raise StravaAuthError(
                f"Strava token refresh failed with HTTP {resp.status_code}."
            )
        try:
            payload = resp.json()
            return TokenBundle(
                access_token=str(payload["access_token"]),
                expires_at=int(payload["expires_at"]),
                refresh_token=str(payload["refresh_token"]),
                updated_at=int(time.time()),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise StravaAuthError(
                "Strava token refresh returned an unexpected payload."
            ) from exc