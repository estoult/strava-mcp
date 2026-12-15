"""Offline test environment for the Strava plugin.

The plugin imports ``hermes_cli`` lazily (only when a credentialed request is
actually made), so the test suite never needs a running Hermes: these helpers
stub the two hermes_cli modules the client touches, and load the repo-root
plugin package the same way the Hermes loader does (``spec_from_file_location``
with ``submodule_search_locations`` — see ``hermes_cli/plugins_loader.py``).
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_PACKAGE = "strava_plugin_under_test"
_STUB_FLAG = "_strava_test_stub"


class ProviderNotSignedIn(RuntimeError):
    """Stub of ``hermes_cli.plugin_provider_requests.ProviderNotSignedIn``."""


class AuthError(RuntimeError):
    """Stub of ``hermes_cli.auth_constants.AuthError``."""

    def __init__(self, message: str = "", code: str = "") -> None:
        super().__init__(message)
        self.code = code


class FakeResponse:
    """Stands in for ``hermes_cli.plugin_provider_requests.ProviderResponse``."""

    def __init__(
        self,
        status: int = 200,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        text: str = "",
    ) -> None:
        self.status = status
        self._json = json_body
        self.headers = headers if headers is not None else {}
        self.body = text.encode("utf-8")

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self) -> Any:
        if self._json is None:
            raise ValueError("no JSON body")
        return self._json


def install_hermes_stub() -> types.ModuleType:
    """Install stub ``hermes_cli`` modules into ``sys.modules`` (once per
    process) and return the fake ``plugin_provider_requests`` module.

    Scripted behaviour per test: append responses/exceptions to ``_scripted``
    (consumed FIFO) and inspect ``_calls``.
    """
    existing = sys.modules.get("hermes_cli")
    if existing is not None and getattr(existing, _STUB_FLAG, False):
        return sys.modules["hermes_cli.plugin_provider_requests"]

    ppr = types.ModuleType("hermes_cli.plugin_provider_requests")
    ppr.ProviderNotSignedIn = ProviderNotSignedIn
    calls: list[dict[str, Any]] = []
    scripted: list[Any] = []

    def credentialed_provider_request(
        provider, method, url, *, json=None, headers=None, timeout=30.0
    ):
        calls.append(
            {"provider": provider, "method": method, "url": url, "timeout": timeout}
        )
        if not scripted:
            raise AssertionError(
                "credentialed_provider_request called with nothing scripted"
            )
        item = scripted.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    ppr.credentialed_provider_request = credentialed_provider_request
    ppr._calls = calls  # type: ignore[attr-defined]
    ppr._scripted = scripted  # type: ignore[attr-defined]

    auth_constants = types.ModuleType("hermes_cli.auth_constants")
    auth_constants.AuthError = AuthError

    hermes_cli = types.ModuleType("hermes_cli")
    hermes_cli.__path__ = []  # mark as a package so submodule imports resolve
    setattr(hermes_cli, _STUB_FLAG, True)
    hermes_cli.plugin_provider_requests = ppr  # type: ignore[attr-defined]
    hermes_cli.auth_constants = auth_constants  # type: ignore[attr-defined]

    sys.modules["hermes_cli"] = hermes_cli
    sys.modules["hermes_cli.plugin_provider_requests"] = ppr
    sys.modules["hermes_cli.auth_constants"] = auth_constants
    return ppr


def load_plugin():
    """Load the repo-root plugin package fresh and return it.

    Each call evicts any previous copy, so test modules never share module
    state (the ``tools._client`` singleton included).
    """
    for name in list(sys.modules):
        if name == PLUGIN_PACKAGE or name.startswith(PLUGIN_PACKAGE + "."):
            del sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        PLUGIN_PACKAGE, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load plugin package from {ROOT}")
    package = importlib.util.module_from_spec(spec)
    package.__package__ = PLUGIN_PACKAGE  # type: ignore[attr-defined]
    package.__path__ = [str(ROOT)]  # type: ignore[attr-defined]
    sys.modules[PLUGIN_PACKAGE] = package
    spec.loader.exec_module(package)
    return package


def reset_scripted(ppr: types.ModuleType) -> None:
    """Clear the scripted queue and call log between tests."""
    ppr._scripted.clear()  # type: ignore[attr-defined]
    ppr._calls.clear()  # type: ignore[attr-defined]