"""Strava plugin for Hermes Agent — read-only tools over Hermes-managed OAuth.

The plugin declares its Strava OAuth client under ``oauth:`` in ``plugin.yaml``;
the user signs in once with ``hermes auth add strava:strava``. Hermes stores the
grant in the active profile's ``auth.json``, refreshes and rotates it, and
attaches the bearer to API calls made through ``credentialed_provider_request``.
Plugin code never sees a token — see ``docs/decisions/0007-hermes-managed-oauth.md``.
"""

from __future__ import annotations

import logging
from pathlib import Path

from .tools import register_tools

logger = logging.getLogger(__name__)

_SKILL_DESCRIPTION = (
    "Read-only Strava access — athlete profile, training stats, activity "
    "lists/details, and per-stream summaries (pace, heart rate, altitude, "
    "power). Use when the user asks about their Strava activities, training "
    "history, or performance data. All tools are read-only."
)


def register(ctx) -> None:
    register_tools(ctx)
    try:
        ctx.register_skill(
            "strava",
            Path(__file__).resolve().parent / "skills" / "strava" / "SKILL.md",
            description=_SKILL_DESCRIPTION,
        )
    except FileNotFoundError:
        # The tools are the product; a missing skill file must not disable them.
        logger.warning(
            "strava plugin: skills/strava/SKILL.md not found; tools registered without the skill"
        )