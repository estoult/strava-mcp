import unittest

from plugin_env import load_plugin

_transforms = load_plugin().transforms

format_duration = _transforms.format_duration
shape_activity = _transforms.shape_activity
shape_athlete = _transforms.shape_athlete
shape_stats = _transforms.shape_stats
summarize_streams = _transforms.summarize_streams


class FormatDurationTest(unittest.TestCase):
    def test_none(self):
        self.assertIsNone(format_duration(None))

    def test_hours(self):
        self.assertEqual(format_duration(5020), "1h 23m")

    def test_minutes(self):
        self.assertEqual(format_duration(305), "5m 05s")

    def test_seconds(self):
        self.assertEqual(format_duration(45), "45s")


class ShapeActivityTest(unittest.TestCase):
    def test_units_and_human_times(self):
        raw = {
            "id": 123,
            "name": "Morning Run",
            "sport_type": "Run",
            "distance": 10000,
            "moving_time": 3000,
            "elapsed_time": 3200,
            "average_speed": 3.0,
            "max_speed": 5.0,
            "elevation_gain": 120.456,
            "average_heartrate": 150.6,
            "calories": 500,
            "start_date_local": "2026-12-01T07:00:00Z",
        }
        out = shape_activity(raw)
        self.assertEqual(out["distance_km"], 10.0)
        self.assertEqual(out["average_speed_kmh"], 10.8)
        self.assertEqual(out["max_speed_kmh"], 18.0)
        self.assertEqual(out["moving_time_s"], 3000)
        self.assertEqual(out["moving_time_human"], "50m 00s")
        self.assertEqual(out["elapsed_time_human"], "53m 20s")
        self.assertEqual(out["elevation_gain_m"], 120.5)
        self.assertEqual(out["average_heartrate"], 150.6)
        self.assertEqual(out["calories"], 500)

    def test_missing_fields_omitted_not_null(self):
        out = shape_activity({"id": 1, "name": "X"})
        self.assertNotIn("average_heartrate", out)
        self.assertNotIn("distance_km", out)
        self.assertNotIn("description", out)

    def test_description_truncated(self):
        out = shape_activity({"id": 1, "description": "a" * 500})
        self.assertLessEqual(len(out["description"]), 201)
        self.assertTrue(out["description"].endswith("…"))


class ShapeAthleteTest(unittest.TestCase):
    def test_name_joined_and_fields_trimmed(self):
        raw = {
            "id": 9,
            "firstname": "Ada",
            "lastname": "Lovelace",
            "username": "ada",
            "city": "London",
            "ftp": 250,
            "extra_junk": "ignored",
        }
        out = shape_athlete(raw)
        self.assertEqual(out["name"], "Ada Lovelace")
        self.assertEqual(out["ftp"], 250)
        self.assertNotIn("extra_junk", out)


class ShapeStatsTest(unittest.TestCase):
    def test_ytd_and_all_buckets(self):
        raw = {
            "ytd_run_totals": {
                "count": 10,
                "distance": 50000,
                "moving_time": 18000,
                "elapsed_time": 19000,
                "elevation_gain": 300.5,
            },
            "all_run_totals": {"count": 100, "distance": 500000},
            "some_other_field": 42,
        }
        out = shape_stats(raw)
        self.assertEqual(out["ytd"]["run"]["count"], 10)
        self.assertEqual(out["ytd"]["run"]["distance_km"], 50.0)
        self.assertEqual(out["ytd"]["run"]["moving_time_human"], "5h 00m")
        self.assertEqual(out["all"]["run"]["count"], 100)
        self.assertNotIn("some_other_field", out)


class SummarizeStreamsTest(unittest.TestCase):
    def test_key_by_type_dict_with_nulls(self):
        payload = {
            "heartrate": [
                {
                    "data": [120, None, 130, None, 140],
                    "original_size": 5,
                    "resolution": "low",
                }
            ],
            "distance": [{"data": [10.0, 20.0, 30.0], "original_size": 3}],
        }
        out = summarize_streams(payload)
        hr = out["streams"]["heartrate"]
        self.assertEqual(hr["points"], 3)  # nulls excluded
        self.assertEqual(hr["min"], 120)
        self.assertEqual(hr["max"], 140)
        self.assertEqual(hr["original_size"], 5)
        dist = out["streams"]["distance"]
        self.assertEqual(dist["total"], 30.0)  # cumulative: final value, not sum
        self.assertNotIn("total", hr)  # non-cumulative stream

    def test_key_by_type_real_shape_dict_values(self):
        # Real key_by_type=true response: each stream value is a DICT, not a list.
        # Regression guard for the points:0 bug (live check against Strava).
        payload = {
            "heartrate": {
                "data": [120, None, 130, None, 140],
                "series_type": "time",
                "original_size": 5,
                "resolution": "high",
            },
            "distance": {
                "data": [10.0, 20.0, 30.0],
                "series_type": "distance",
                "original_size": 3,
                "resolution": "high",
            },
            "time": {
                "data": [0, 100, 250],
                "series_type": "time",
                "original_size": 3,
                "resolution": "high",
            },
        }
        out = summarize_streams(payload)
        hr = out["streams"]["heartrate"]
        self.assertEqual(hr["points"], 3)  # nulls excluded, not 0
        self.assertEqual(hr["min"], 120)
        self.assertEqual(hr["max"], 140)
        self.assertEqual(hr["original_size"], 5)
        dist = out["streams"]["distance"]
        self.assertEqual(dist["points"], 3)
        self.assertEqual(dist["total"], 30.0)  # cumulative: final value
        t = out["streams"]["time"]
        self.assertEqual(t["total"], 250)  # cumulative seconds since start

    def test_plain_list_payload(self):
        payload = [
            {"type": "time", "data": [0, 1, 2], "original_size": 3},
            {"type": "broken"},  # no data -> skipped
        ]
        out = summarize_streams(payload)
        self.assertIn("time", out["streams"])
        self.assertEqual(out["streams"]["time"]["points"], 3)
        self.assertNotIn("broken", out["streams"])

    def test_downsampling_caps_series_but_keeps_endpoints(self):
        n = 1000
        payload = {"time": [{"data": list(range(n)), "original_size": n}]}
        out = summarize_streams(payload, max_points=100)
        entry = out["streams"]["time"]
        self.assertEqual(entry["original_size"], n)
        sampled = entry["sampled_series"]
        self.assertLessEqual(len(sampled), 101)
        self.assertEqual(sampled[0], 0)
        self.assertEqual(sampled[-1], n - 1)

    def test_no_sampling_when_under_cap(self):
        payload = {"time": [{"data": [1, 2, 3], "original_size": 3}]}
        out = summarize_streams(payload, max_points=100)
        self.assertNotIn("sampled_series", out["streams"]["time"])

    def test_latlng_series_reports_points_only(self):
        payload = {"latlng": [{"data": [[1.0, 2.0], [3.0, 4.0]], "original_size": 2}]}
        out = summarize_streams(payload)
        entry = out["streams"]["latlng"]
        self.assertEqual(entry["points"], 2)
        self.assertNotIn("min", entry)

    def test_empty_payload(self):
        self.assertEqual(summarize_streams({})["streams"], {})
        self.assertEqual(summarize_streams(None)["streams"], {})


if __name__ == "__main__":
    unittest.main()