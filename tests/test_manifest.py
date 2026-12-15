"""Manifest invariants for plugin.yaml — the contract Hermes and the catalog
CI enforce. Skipped when PyYAML is absent (the rest of the suite is
stdlib-only)."""

import unittest
from importlib.util import find_spec

from plugin_env import ROOT, load_plugin

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency
    yaml = None


@unittest.skipUnless(
    yaml is not None and find_spec("yaml") is not None,
    "PyYAML not installed (pip install pyyaml to run manifest checks)",
)
class ManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(ROOT / "plugin.yaml", encoding="utf-8") as fh:
            cls.manifest = yaml.safe_load(fh)

    def test_identity_and_floor(self):
        self.assertEqual(self.manifest["name"], "strava")
        self.assertEqual(self.manifest["manifest_version"], 1)
        self.assertEqual(self.manifest["kind"], "standalone")
        # The oauth: route and credentialed_provider_request ship together in
        # v0.22.3 — that is the floor this plugin needs.
        self.assertEqual(self.manifest["requires_hermes"], ">=0.22.3")

    def test_oauth_entry(self):
        entries = self.manifest["oauth"]
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry["id"], "strava")
        self.assertTrue(entry["authorize_url"].startswith("https://"))
        self.assertTrue(entry["token_url"].startswith("https://"))
        # `read` alone 401s on /activities — activity:read_all is required.
        self.assertIn("read", entry["scopes"])
        self.assertIn("activity:read_all", entry["scopes"])
        self.assertEqual(entry["client_id_env"], "STRAVA_CLIENT_ID")
        self.assertEqual(entry["client_secret_env"], "STRAVA_CLIENT_SECRET")
        # Bearer is attached only for these hosts (HTTPS:443 only).
        self.assertEqual(entry["hosts"], ["www.strava.com"])
        self.assertIn(
            entry.get("redirect_host", "127.0.0.1"), ("127.0.0.1", "localhost")
        )

    def test_declared_tools_match_registration(self):
        pkg = load_plugin()
        registered = [schema["name"] for schema in pkg.tools.ALL_SCHEMAS]
        self.assertEqual(self.manifest["provides_tools"], registered)

    def test_no_hard_runtime_env(self):
        # Client credentials are read by `hermes auth add` at sign-in time
        # (declared under optional_env), not required to load the plugin.
        self.assertEqual(self.manifest["requires_env"], [])
        self.assertIn("STRAVA_CLIENT_ID", self.manifest["optional_env"])
        self.assertIn("STRAVA_CLIENT_SECRET", self.manifest["optional_env"])


if __name__ == "__main__":
    unittest.main()