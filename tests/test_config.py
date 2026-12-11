import tempfile
import unittest
from pathlib import Path

from strava_mcp.config import Config, ConfigError


class ConfigTest(unittest.TestCase):
    def test_missing_credentials_raise_actionable_error(self):
        with self.assertRaises(ConfigError) as ctx:
            Config.from_env(env={})
        self.assertIn("STRAVA_CLIENT_ID", str(ctx.exception))

    def test_partial_credentials_raise(self):
        with self.assertRaises(ConfigError):
            Config.from_env(env={"STRAVA_CLIENT_ID": "123"})

    def test_minimal_config_without_bootstrap_token(self):
        cfg = Config.from_env(
            env={"STRAVA_CLIENT_ID": "123", "STRAVA_CLIENT_SECRET": "***"}
        )
        self.assertEqual(cfg.client_id, "123")
        self.assertIsNone(cfg.bootstrap_refresh_token)

    def test_state_dir_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config.from_env(
                env={
                    "STRAVA_CLIENT_ID": "1",
                    "STRAVA_CLIENT_SECRET": "***",
                    "STRAVA_MCP_STATE_DIR": tmp,
                }
            )
            self.assertEqual(cfg.state_dir, Path(tmp))

    def test_blank_values_treated_as_missing(self):
        with self.assertRaises(ConfigError):
            Config.from_env(
                env={"STRAVA_CLIENT_ID": "  ", "STRAVA_CLIENT_SECRET": ""}
            )


if __name__ == "__main__":
    unittest.main()