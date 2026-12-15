"""Offline tests for strava_client: URL building, status mapping, rate-limit
parsing and endpoint paths — everything the plugin does around the credentialed
request, with Hermes' credentialed_provider_request stubbed (no live API)."""

import unittest
from urllib.parse import parse_qs, urlsplit

from plugin_env import (
    AuthError,
    FakeResponse,
    ProviderNotSignedIn,
    install_hermes_stub,
    load_plugin,
    reset_scripted,
)

_ppr = install_hermes_stub()
_pkg = load_plugin()
client_mod = _pkg.strava_client


class RequestTest(unittest.TestCase):
    def setUp(self):
        reset_scripted(_ppr)
        self.client = client_mod.StravaClient()

    def test_request_builds_url_and_calls_hermes(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"id": 1}))
        out = self.client.request("/activities", {"page": 2, "per_page": 50})
        self.assertEqual(out, {"id": 1})
        call = _ppr._calls[-1]
        self.assertEqual(call["provider"], "strava")
        self.assertEqual(call["method"], "GET")
        self.assertEqual(
            call["url"], "https://www.strava.com/api/v3/activities?page=2&per_page=50"
        )

    def test_query_values_are_url_encoded(self):
        _ppr._scripted.append(FakeResponse(200, json_body=[]))
        self.client.list_activities(type_="Trail Run")
        parts = urlsplit(_ppr._calls[-1]["url"])
        self.assertEqual(parse_qs(parts.query)["type"], ["Trail Run"])

    def test_429_raises_rate_limited_with_reset_hint(self):
        _ppr._scripted.append(FakeResponse(429))
        with self.assertRaises(client_mod.RateLimitedError) as ctx:
            self.client.get_athlete()
        self.assertIn("429", str(ctx.exception))
        self.assertIn("quarter-hour", str(ctx.exception))

    def test_401_maps_to_auth_required_with_signin_command(self):
        _ppr._scripted.append(FakeResponse(401, json_body={"message": "Unauthorized"}))
        with self.assertRaises(client_mod.StravaAuthRequired) as ctx:
            self.client.get_athlete()
        self.assertIn("hermes auth add strava:strava", str(ctx.exception))

    def test_404_message_comes_from_body(self):
        _ppr._scripted.append(
            FakeResponse(
                404,
                json_body={"message": "Activity Not Found"},
                text='{"message": "Activity Not Found"}',
            )
        )
        with self.assertRaises(client_mod.StravaAPIError) as ctx:
            self.client.get_activity(123)
        self.assertEqual(ctx.exception.status, 404)
        self.assertIn("Activity Not Found", str(ctx.exception))

    def test_403_inactive_app_message_preserved(self):
        _ppr._scripted.append(
            FakeResponse(
                403,
                json_body={
                    "message": "Application Inactive",
                    "resource": "Application",
                    "field": "Status",
                    "code": "Inactive",
                },
            )
        )
        with self.assertRaises(client_mod.StravaAPIError) as ctx:
            self.client.get_athlete()
        self.assertIn("Application Inactive", str(ctx.exception))

    def test_provider_not_signed_in_maps_to_auth_required(self):
        _ppr._scripted.append(
            ProviderNotSignedIn(
                "no signed-in requests for 'strava'; run `hermes auth add strava:strava`"
            )
        )
        with self.assertRaises(client_mod.StravaAuthRequired) as ctx:
            self.client.get_athlete()
        self.assertIn("hermes auth add strava:strava", str(ctx.exception))

    def test_auth_error_codes_map_to_actionable_messages(self):
        cases = {
            "oauth_client_id_missing": "STRAVA_CLIENT_ID",
            "oauth_client_secret_missing": "STRAVA_CLIENT_SECRET",
            "invalid_client": "settings/api",
            "unauthorized_client": "settings/api",
            "invalid_scope": "activity:read_all",
            "oauth_refresh_failed": "again later",
        }
        for code, fragment in cases.items():
            with self.subTest(code=code):
                reset_scripted(_ppr)
                _ppr._scripted.append(AuthError("boom", code=code))
                with self.assertRaises(client_mod.StravaAuthRequired) as ctx:
                    self.client.get_athlete()
                self.assertIn(fragment, str(ctx.exception))

    def test_unknown_auth_error_code_includes_detail_and_command(self):
        reset_scripted(_ppr)
        _ppr._scripted.append(AuthError("weird failure", code="some_new_code"))
        with self.assertRaises(client_mod.StravaAuthRequired) as ctx:
            self.client.get_athlete()
        self.assertIn("some_new_code", str(ctx.exception))
        self.assertIn("hermes auth add strava:strava", str(ctx.exception))

    def test_permission_error_maps_to_api_error(self):
        _ppr._scripted.append(PermissionError("host not allowed"))
        with self.assertRaises(client_mod.StravaAPIError) as ctx:
            self.client.get_athlete()
        self.assertEqual(ctx.exception.status, 0)
        self.assertIn("credential request refused", str(ctx.exception))

    def test_rate_limit_headers_parsed(self):
        _ppr._scripted.append(
            FakeResponse(
                200,
                json_body={"id": 1},
                headers={
                    "X-RateLimit-Limit": "200,2000",
                    "X-RateLimit-Usage": "5,120",
                    "X-ReadRateLimit-Limit": "100,1000",
                    "X-ReadRateLimit-Usage": "3,80",
                },
            )
        )
        self.client.get_athlete()
        info = self.client.last_rate_limit
        self.assertIsNotNone(info)
        self.assertEqual((info.limit_short, info.limit_long), (200, 2000))
        self.assertEqual((info.usage_short, info.usage_long), (5, 120))
        self.assertEqual((info.read_limit_short, info.read_limit_long), (100, 1000))
        self.assertEqual((info.read_usage_short, info.read_usage_long), (3, 80))

    def test_rate_limit_headers_absent(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"id": 1}))
        self.client.get_athlete()
        self.assertIsNone(self.client.last_rate_limit)

    def test_seconds_until_next_quarter_hour_is_bounded(self):
        wait = client_mod.seconds_until_next_quarter_hour()
        self.assertGreaterEqual(wait, 1)
        self.assertLessEqual(wait, 901)


class EndpointTest(unittest.TestCase):
    def setUp(self):
        reset_scripted(_ppr)
        self.client = client_mod.StravaClient()

    def test_get_athlete_stats_path(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"ytd_run_totals": {}}))
        self.client.get_athlete_stats(42)
        self.assertIn("/athletes/42/stats", _ppr._calls[-1]["url"])

    def test_list_activities_sends_filters(self):
        _ppr._scripted.append(FakeResponse(200, json_body=[{"id": 1}]))
        out = self.client.list_activities(
            after=100, before=200, type_="Run", page=2, per_page=10
        )
        self.assertEqual(out, [{"id": 1}])
        url = _ppr._calls[-1]["url"]
        self.assertIn("after=100", url)
        self.assertIn("before=200", url)
        self.assertIn("type=Run", url)
        self.assertIn("page=2", url)
        self.assertIn("per_page=10", url)

    def test_list_activities_non_list_returns_empty(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"message": "unexpected"}))
        self.assertEqual(self.client.list_activities(), [])

    def test_get_activity_streams_params(self):
        _ppr._scripted.append(FakeResponse(200, json_body={"time": {"data": [0, 1]}}))
        self.client.get_activity_streams(7, ["time", "distance"])
        url = _ppr._calls[-1]["url"]
        self.assertIn("/activities/7/streams", url)
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["key_by_type"], ["true"])
        self.assertEqual(query["keys"], ["time,distance"])


if __name__ == "__main__":
    unittest.main()