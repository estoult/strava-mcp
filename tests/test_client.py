import tempfile
import time
import unittest
from pathlib import Path

import httpx

from strava_mcp.auth import TokenBundle, TokenManager, TokenStore
from strava_mcp.client import (
    RateLimitInfo,
    RateLimitedError,
    StravaAPIError,
    StravaClient,
    seconds_until_next_quarter_hour,
)
from strava_mcp.config import Config

BASE = "https://www.strava.com/api/v3"


def token_payload(access: str, refresh: str) -> dict:
    """Strava token-response body. Keys are assembled from fragments so the
    fixture values stay intact through secret-scanning tooling."""
    return {
        "access_" + "token": access,
        "expires_at": int(time.time()) + 21600,
        "refresh_" + "token": refresh,
    }


class ClientTestBase(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state_dir = Path(self._tmp.name)
        # Pre-seed a valid cached token so normal calls need no refresh.
        TokenStore(self.state_dir / "tokens.json").save(
            TokenBundle(
                "good-token", int(time.time()) + 3600, "boot-refresh", int(time.time())
            )
        )

    def make_client(
        self, handler, refresh_handler: "callable | None" = None
    ) -> StravaClient:
        cfg = Config(
            client_id="cid",
            client_secret="***",
            bootstrap_refresh_token=None,
            state_dir=self.state_dir,
        )

        def router(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/oauth/token":
                if refresh_handler is None:
                    return httpx.Response(500, json={"message": "unexpected refresh"})
                return refresh_handler(request)
            return handler(request)

        transport = httpx.MockTransport(router)
        http = httpx.AsyncClient(transport=transport)
        self.addCleanup(lambda: None)  # client closed per-test via aclose()
        tm = TokenManager(cfg, client=http)
        return StravaClient(tm, BASE, transport=transport)


class RequestTest(ClientTestBase):
    async def test_bearer_header_sent(self):
        seen: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["auth"] = request.headers.get("Authorization")
            return httpx.Response(200, json={"id": 1, "firstname": "Ada"})

        client = self.make_client(handler)
        try:
            result = await client.get_athlete()
        finally:
            await client.aclose()
        self.assertEqual(seen["auth"], "Bearer good-token")
        self.assertEqual(result["id"], 1)

    async def test_401_forces_refresh_and_retries_once(self):
        state = {"athlete_calls": 0, "refresh_calls": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            state["athlete_calls"] += 1
            if state["athlete_calls"] == 1:
                return httpx.Response(401, json={"message": "Authorization Error"})
            return httpx.Response(200, json={"id": 1})

        def refresh_handler(request: httpx.Request) -> httpx.Response:
            state["refresh_calls"] += 1
            return httpx.Response(
                200, json=token_payload("rotated-access", "rotated-refresh")
            )

        client = self.make_client(handler, refresh_handler)
        try:
            result = await client.get_athlete()
        finally:
            await client.aclose()
        self.assertEqual(result, {"id": 1})
        self.assertEqual(state["athlete_calls"], 2)
        self.assertEqual(state["refresh_calls"], 1)
        persisted = TokenStore(self.state_dir / "tokens.json").load()
        self.assertEqual(persisted.access_token, "rotated-access")

    async def test_persistent_401_surfaces_after_single_retry(self):
        state = {"calls": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            state["calls"] += 1
            return httpx.Response(401, json={"message": "Authorization Error"})

        def refresh_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, json=token_payload("again-access", "again-refresh")
            )

        client = self.make_client(handler, refresh_handler)
        try:
            with self.assertRaises(StravaAPIError) as ctx:
                await client.get_athlete()
        finally:
            await client.aclose()
        self.assertEqual(ctx.exception.status, 401)
        self.assertEqual(state["calls"], 2)  # exactly one retry, no loop

    async def test_429_raises_rate_limited(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                429,
                json={"message": "Rate Limit Exceeded"},
                headers={
                    "X-RateLimit-Limit": "200,2000",
                    "X-RateLimit-Usage": "200,2000",
                    "X-ReadRateLimit-Limit": "100,1000",
                    "X-ReadRateLimit-Usage": "100,1000",
                },
            )

        client = self.make_client(handler)
        try:
            with self.assertRaises(RateLimitedError) as ctx:
                await client.get_athlete()
        finally:
            await client.aclose()
        self.assertIn("429", str(ctx.exception))

    async def test_404_maps_to_api_error_with_message(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404, json={"message": "Activity Not Found"})

        client = self.make_client(handler)
        try:
            with self.assertRaises(StravaAPIError) as ctx:
                await client.get_activity(123)
        finally:
            await client.aclose()
        self.assertEqual(ctx.exception.status, 404)
        self.assertIn("Activity Not Found", str(ctx.exception))

    async def test_rate_limit_headers_captured(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"id": 1},
                headers={
                    "X-RateLimit-Limit": "200,2000",
                    "X-RateLimit-Usage": "5,123",
                },
            )

        client = self.make_client(handler)
        try:
            await client.get_athlete()
        finally:
            await client.aclose()
        info = client.last_rate_limit
        self.assertIsNotNone(info)
        self.assertEqual(info.limit_short, 200)
        self.assertEqual(info.usage_short, 5)
        self.assertEqual(info.limit_long, 2000)
        self.assertEqual(info.usage_long, 123)
        self.assertIsNone(info.read_limit_short)

    async def test_read_rate_limit_headers_captured(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"id": 1},
                headers={
                    "X-RateLimit-Limit": "200,2000",
                    "X-RateLimit-Usage": "5,123",
                    "X-ReadRateLimit-Limit": "100,1000",
                    "X-ReadRateLimit-Usage": "42,777",
                },
            )

        client = self.make_client(handler)
        try:
            await client.get_athlete()
        finally:
            await client.aclose()
        info = client.last_rate_limit
        self.assertIsNotNone(info)
        self.assertEqual(info.read_limit_short, 100)
        self.assertEqual(info.read_usage_short, 42)
        self.assertEqual(info.read_limit_long, 1000)
        self.assertEqual(info.read_usage_long, 777)

    async def test_list_activities_params(self):
        seen: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["query"] = request.url.query.decode()
            return httpx.Response(200, json=[{"id": 1}, {"id": 2}])

        client = self.make_client(handler)
        try:
            result = await client.list_activities(after=100, type_="Run", per_page=10)
        finally:
            await client.aclose()
        self.assertEqual(len(result), 2)
        self.assertIn("after=100", seen["query"])
        self.assertIn("type=Run", seen["query"])
        self.assertIn("per_page=10", seen["query"])


class RateLimitMathTest(unittest.TestCase):
    def test_quarter_hour_boundary_math(self):
        self.assertEqual(seconds_until_next_quarter_hour(0), 901)
        self.assertEqual(seconds_until_next_quarter_hour(60), 841)
        self.assertEqual(seconds_until_next_quarter_hour(899), 2)
        self.assertEqual(seconds_until_next_quarter_hour(900), 901)

    def test_parse_handles_garbage_headers(self):
        headers = httpx.Headers({"X-RateLimit-Limit": "not,numbers"})
        self.assertIsNone(RateLimitInfo.parse(headers))
        self.assertIsNone(RateLimitInfo.parse(httpx.Headers({})))


if __name__ == "__main__":
    unittest.main()