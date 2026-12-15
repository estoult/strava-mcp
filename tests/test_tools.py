"""Offline tests for the registered tools: argument validation, shaping,
pagination and the error-JSON contract (no tracebacks, actionable auth hints),
with Hermes' credentialed_provider_request stubbed (no live API)."""

import calendar
import json as _json
import unittest
from datetime import datetime, timezone

from plugin_env import (
    FakeResponse,
    ProviderNotSignedIn,
    install_hermes_stub,
    load_plugin,
    reset_scripted,
)

_ppr = install_hermes_stub()
_pkg = load_plugin()
tools = _pkg.tools


def _call(handler, args):
    return _json.loads(handler(args))


def _epoch(year, month, day):
    return calendar.timegm(
        datetime(year, month, day, tzinfo=timezone.utc).timetuple()
    )


def _fake_client(**methods):
    return type("FakeClient", (), methods)()


class HandlerTest(unittest.TestCase):
    def setUp(self):
        reset_scripted(_ppr)
        tools._client = None  # fresh singleton per test

    # -- happy paths ---------------------------------------------------------

    def test_profile_shapes_result(self):
        _ppr._scripted.append(
            FakeResponse(
                200,
                json_body={
                    "id": 9,
                    "firstname": "Ada",
                    "lastname": "Lovelace",
                    "ftp": 250,
                },
            )
        )
        out = _call(tools._handle_get_athlete_profile, {})
        self.assertEqual(out["result"]["name"], "Ada Lovelace")
        self.assertEqual(out["result"]["ftp"], 250)

    def test_stats_fetches_profile_then_stats(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"id": 9}))
        _ppr._scripted.append(
            FakeResponse(
                200,
                json_body={
                    "ytd_run_totals": {"count": 1, "distance": 5000, "moving_time": 600}
                },
            )
        )
        out = _call(tools._handle_get_athlete_stats, {})
        self.assertEqual(out["result"]["ytd"]["run"]["count"], 1)
        self.assertEqual(out["result"]["ytd"]["run"]["distance_km"], 5.0)
        self.assertIn("/athletes/9/stats", _ppr._calls[-1]["url"])

    def test_stats_missing_id_is_error(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"firstname": "no id"}))
        out = _call(tools._handle_get_athlete_stats, {})
        self.assertIn("error", out)
        self.assertNotIn("result", out)

    def test_list_activities_shapes_and_clamps_limit(self):
        batch = [
            {
                "id": i,
                "name": f"A{i}",
                "distance": 1000.0 * (i + 1),
                "moving_time": 600,
                "sport_type": "Run",
            }
            for i in range(5)
        ]
        _ppr._scripted.append(FakeResponse(200, json_body=batch))
        out = _call(tools._handle_list_activities, {"limit": 500})  # clamped to 200
        self.assertEqual(out["result"]["count"], 5)
        self.assertEqual(len(out["result"]["activities"]), 5)
        self.assertEqual(out["result"]["activities"][0]["distance_km"], 1.0)
        # Batch shorter than per_page -> pagination stops after one request.
        self.assertEqual(len(_ppr._calls), 1)

    def test_list_activities_date_filters_become_epoch(self):
        _ppr._scripted.append(FakeResponse(200, json_body=[]))
        _call(
            tools._handle_list_activities,
            {"after_date": "2026-01-01", "before_date": "2026-06-01"},
        )
        url = _ppr._calls[-1]["url"]
        self.assertIn(f"after={_epoch(2026, 1, 1)}", url)
        self.assertIn(f"before={_epoch(2026, 6, 1)}", url)

    def test_list_activities_bad_date_is_error_before_any_request(self):
        out = _call(tools._handle_list_activities, {"after_date": "not-a-date"})
        self.assertIn("after_date", out["error"])
        self.assertEqual(len(_ppr._calls), 0)

    def test_get_activity_requires_integer(self):
        for args in ({}, {"activity_id": "abc"}):
            with self.subTest(args=args):
                out = _call(tools._handle_get_activity, args)
                self.assertIn("activity_id must be an integer", out["error"])
        self.assertEqual(len(_ppr._calls), 0)

    def test_get_activity_happy(self):
        _ppr._scripted.append(
            FakeResponse(
                200,
                json_body={
                    "id": 5,
                    "name": "Ride",
                    "distance": 20000,
                    "moving_time": 3600,
                    "sport_type": "Ride",
                },
            )
        )
        out = _call(tools._handle_get_activity, {"activity_id": 5})
        self.assertEqual(out["result"]["distance_km"], 20.0)
        self.assertEqual(out["result"]["name"], "Ride")

    def test_streams_validation_unknown_type(self):
        out = _call(
            tools._handle_get_activity_streams,
            {"activity_id": 1, "stream_types": "time,nonsense"},
        )
        self.assertIn("nonsense", out["error"])
        self.assertEqual(len(_ppr._calls), 0)

    def test_streams_validation_empty(self):
        out = _call(
            tools._handle_get_activity_streams,
            {"activity_id": 1, "stream_types": " , "},
        )
        self.assertIn("must not be empty", out["error"])

    def test_streams_bad_max_points(self):
        out = _call(
            tools._handle_get_activity_streams,
            {"activity_id": 1, "stream_types": "time", "max_points": "many"},
        )
        self.assertIn("max_points must be an integer", out["error"])

    def test_streams_happy(self):
        _ppr._scripted.append(
            FakeResponse(
                200, json_body={"time": {"data": [0, 100, 250], "original_size": 3}}
            )
        )
        out = _call(
            tools._handle_get_activity_streams,
            {"activity_id": 3, "stream_types": "time"},
        )
        self.assertEqual(out["result"]["streams"]["time"]["total"], 250)

    # -- error mapping -------------------------------------------------------

    def test_auth_required_error_json_names_signin_command(self):
        _ppr._scripted.append(
            ProviderNotSignedIn("run `hermes auth add strava:strava` first")
        )
        out = _call(tools._handle_get_athlete_profile, {})
        self.assertIn("hermes auth add strava:strava", out["error"])

    def test_rate_limited_error_json(self):
        _ppr._scripted.append(FakeResponse(429))
        out = _call(tools._handle_get_activity, {"activity_id": 1})
        self.assertIn("429", out["error"])

    def test_api_error_json_carries_strava_message(self):
        _ppr._scripted.append(
            FakeResponse(404, json_body={"message": "Activity Not Found"})
        )
        out = _call(tools._handle_get_activity, {"activity_id": 999})
        self.assertIn("Activity Not Found", out["error"])

    def test_unexpected_exception_is_isolated(self):
        class Boom(Exception):
            pass

        def explode(*a, **k):
            raise Boom("kaboom")

        original = tools._get_client
        tools._get_client = lambda: _fake_client(get_athlete=explode)
        try:
            out = _call(tools._handle_get_athlete_profile, {})
        finally:
            tools._get_client = original
        # Type name surfaced, no traceback, sign-in hint attached.
        self.assertIn("Boom", out["error"])
        self.assertIn("hermes auth add strava:strava", out["error"])

    def test_systemexit_is_isolated(self):
        # A stray SystemExit from deep inside must not kill the agent turn.
        def die(*a, **k):
            raise SystemExit(3)

        original = tools._get_client
        tools._get_client = lambda: _fake_client(get_athlete=die)
        try:
            out = _call(tools._handle_get_athlete_profile, {})
        finally:
            tools._get_client = original
        self.assertIn("error", out)

    def test_keyboard_interrupt_propagates(self):
        def interrupt(*a, **k):
            raise KeyboardInterrupt

        original = tools._get_client
        tools._get_client = lambda: _fake_client(get_athlete=interrupt)
        try:
            with self.assertRaises(KeyboardInterrupt):
                tools._handle_get_athlete_profile({})
        finally:
            tools._get_client = original


class RegisterToolsTest(unittest.TestCase):
    def test_registers_five_strava_tools_and_skill(self):
        registered: list[dict] = []
        skills: list[tuple] = []

        class FakeCtx:
            def register_tool(self, **kwargs):
                registered.append(kwargs)

            def register_skill(self, name, path, description="", **kwargs):
                skills.append((name, str(path)))

        _pkg.register(FakeCtx())

        names = [r["name"] for r in registered]
        self.assertEqual(
            names,
            [
                "strava_get_athlete_profile",
                "strava_get_athlete_stats",
                "strava_list_activities",
                "strava_get_activity",
                "strava_get_activity_streams",
            ],
        )
        for r in registered:
            self.assertEqual(r["toolset"], "strava")
            self.assertTrue(callable(r["handler"]))
            self.assertEqual(r["schema"]["name"], r["name"])
        self.assertEqual([s[0] for s in skills], ["strava"])


if __name__ == "__main__":
    unittest.main()