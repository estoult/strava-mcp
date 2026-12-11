"""Environment-based configuration.

Secrets live only in environment variables (or the local token cache); this module
never logs or echoes their values.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_BASE_URL = "https://www.strava.com/api/v3"
DEFAULT_TOKEN_URL = "https://www.strava.com/oauth/token"


class ConfigError(RuntimeError):
    """Raised when the server cannot be configured from the environment."""


def default_state_dir() -> Path:
    """Per-user directory for the local token cache (platform dependent)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / "strava-mcp"
        return Path.home() / ".strava-mcp"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "strava-mcp"


@dataclass(frozen=True)
class Config:
    client_id: str
    client_secret: str
    bootstrap_refresh_token: str | None
    state_dir: Path
    base_url: str = DEFAULT_BASE_URL
    token_url: str = DEFAULT_TOKEN_URL

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Config":
        env = os.environ if env is None else env
        client_id = (env.get("STRAVA_CLIENT_ID") or "").strip()
        client_secret = (env.get("STRAVA_CLIENT_SECRET") or "").strip()
        if not client_id or not client_secret:
            raise ConfigError(
                "Strava MCP is not configured: set the STRAVA_CLIENT_ID and "
                "STRAVA_CLIENT_SECRET environment variables "
                "(see docs/development.md for setup)."
            )
        refresh = (env.get("STRAVA_REFRESH_TOKEN") or "").strip() or None
        state = (env.get("STRAVA_MCP_STATE_DIR") or "").strip()
        state_dir = Path(state).expanduser() if state else default_state_dir()
        kwargs = {
            "client_id": client_id,
            "client_secret": client_secret,
            "bootstrap_refresh_token": refresh,
            "state_dir": state_dir,
        }
        return cls(**kwargs)