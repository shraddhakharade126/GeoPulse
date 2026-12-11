import json
import os
import unittest
from unittest.mock import mock_open, patch

from api.app import ApiConfigurationError, _connect, app


class GeoPulseApiTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    @patch("api.app._query_rows", return_value=[{
        "min_date": "2026-11-15",
        "max_date": "2026-11-15",
    }])
    def test_date_range_reports_available_mart_coverage(self, query_rows):
        response = self.client.get("/api/date-range")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["max_date"], "2026-11-15")
        self.assertEqual(response.get_json()["timezone"], "Asia/Kolkata")
        self.assertIn("FCT_HOURLY_STORE_FOOTFALL", query_rows.call_args.args[0])

    @patch("api.app._query_rows", return_value=[{
        "store_id": "STORE001",
        "store_name": "Example Store",
        "latitude": 18.5,
        "longitude": 73.9,
    }])
    def test_stores_reads_location_rows(self, query_rows):
        response = self.client.get("/api/stores")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"][0]["store_id"], "STORE001")
        self.assertIn("RAW.STORE_LOCATIONS", query_rows.call_args.args[0])

    @patch(
        "api.app._connect",
        side_effect=ApiConfigurationError(
            "Missing server-side Snowflake settings: SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER"
        ),
    )
    def test_missing_snowflake_settings_are_reported_without_credentials(self, connect):
        response = self.client.get("/api/stores")

        self.assertEqual(response.status_code, 503)
        self.assertIn("SNOWFLAKE_ACCOUNT", response.get_json()["error"])
        self.assertNotIn("password", response.get_json()["error"].lower())

    @patch.dict(
        os.environ,
        {"SNOWFLAKE_ACCOUNT": "test-account", "SNOWFLAKE_USER": "test-user"},
    )
    @patch("api.app.snowflake.connector.connect")
    def test_snowflake_session_is_reused_between_requests(self, connect):
        connection = connect.return_value
        connection.is_closed.return_value = False

        with patch("api.app._snowflake_connection", None):
            first = _connect()
            second = _connect()

        self.assertIs(first, second)
        connect.assert_called_once()

    @patch("api.app._query_rows", return_value=[])
    def test_hourly_endpoint_applies_validated_filters(self, query_rows):
        response = self.client.get(
            "/api/footfall/hourly?start_date=2026-11-15&end_date=2026-11-15"
            "&store_id=STORE001&time_period=MORNING"
        )

        self.assertEqual(response.status_code, 200)
        sql, params = query_rows.call_args.args
        self.assertIn("f.STORE_ID = %s", sql)
        self.assertIn("THEN 'MORNING'", sql)
        self.assertEqual(params, ("2026-11-15", "2026-11-15", "STORE001", "MORNING"))

    @patch("api.app._query_rows")
    def test_invalid_date_range_is_rejected_before_query(self, query_rows):
        response = self.client.get(
            "/api/visitors/unique?start_date=2026-11-16&end_date=2026-11-15"
        )

        self.assertEqual(response.status_code, 400)
        query_rows.assert_not_called()

    @patch("api.app._query_rows", return_value=[])
    def test_unique_visitors_accepts_date_store_and_period_filters(self, query_rows):
        response = self.client.get(
            "/api/visitors/unique?start_date=2026-11-15&end_date=2026-11-15"
            "&store_id=STORE001&time_period=EVENING"
        )

        self.assertEqual(response.status_code, 200)
        sql, params = query_rows.call_args.args
        self.assertIn("MART_STORE_UNIQUE_VISITORS", sql)
        self.assertEqual(
            params,
            ("2026-11-15", "2026-11-15", "STORE001", "EVENING"),
        )

    @patch("api.app._query_rows", return_value=[])
    def test_overlap_store_filter_matches_either_pair_side(self, query_rows):
        response = self.client.get(
            "/api/overlap?store_id=STORE001&time_period=EVENING"
        )

        self.assertEqual(response.status_code, 200)
        sql, params = query_rows.call_args.args
        self.assertIn("(STORE_ID_A = %s OR STORE_ID_B = %s)", sql)
        self.assertEqual(params, ("EVENING", "STORE001", "STORE001"))

    @patch("api.app._query_rows", return_value=[{
        "store_id": "STORE001",
        "store_name": "Example Store",
        "geojson": json.dumps({
            "type": "Polygon",
            "coordinates": [[[73.9, 18.5], [73.91, 18.5], [73.9, 18.5]]],
        }),
    }])
    def test_catchments_returns_geojson_feature_collection(self, query_rows):
        response = self.client.get("/api/catchments")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["type"], "FeatureCollection")
        self.assertEqual(body["features"][0]["properties"]["store_id"], "STORE001")
        self.assertEqual(body["metadata"]["radius_meters"], 500)

    @patch("api.app._query_rows", return_value=[{
        "store_id_a": "STORE001",
        "store_name_a": "Store A",
        "store_id_b": "STORE002",
        "store_name_b": "Store B",
        "visit_date": "2026-11-15",
        "time_period": "ALL_DAY",
        "unique_visitors_a": 100,
        "unique_visitors_b": 80,
        "overlapping_visitors": 25,
        "overlap_percent_a": 25.0,
        "overlap_percent_b": 31.25,
        "jaccard_similarity": 0.1613,
    }])
    def test_cannibalization_alias_returns_overlap_rows(self, query_rows):
        response = self.client.get(
            "/api/cannibalization?start_date=2026-11-15"
            "&end_date=2026-11-15&store_id=STORE001&time_period=ALL_DAY"
        )

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["data"][0]["overlap_percent_a"], 25.0)
        self.assertIn("not evidence", body["interpretation"])

    @patch("api.app.os.path.isfile", return_value=False)
    def test_hexagons_reports_missing_processed_artifact(self, isfile):
        response = self.client.get("/api/hexagons")

        self.assertEqual(response.status_code, 503)
        self.assertIn("aggregate_h3_traffic.py", response.get_json()["error"])

    def test_hexagons_rejects_invalid_hour(self):
        response = self.client.get("/api/hexagons?hour=24")

        self.assertEqual(response.status_code, 400)
        self.assertIn("0 to 23", response.get_json()["error"])

    def test_hexagons_reads_processed_geojson(self):
        response = self.client.get(
            "/api/hexagons?date=2026-11-15&hour=18&store_id=STORE001"
        )

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["type"], "FeatureCollection")
        for feature in body["features"]:
            self.assertEqual(feature["properties"]["visit_date"], "2026-11-15")
            self.assertEqual(feature["properties"]["hour"], 18)
            self.assertEqual(feature["properties"]["store_id"], "STORE001")

    @patch("api.app.os.path.isfile", return_value=True)
    @patch(
        "builtins.open",
        new_callable=mock_open,
        read_data=json.dumps({
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {
                        "h3_index": "8860884051fffff",
                        "date": "2026-11-15",
                        "hour": 0,
                        "total_pings": 12,
                        "unique_devices": 12,
                    },
                },
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {
                        "h3_index": "8860884053fffff",
                        "date": "2026-11-15",
                        "hour": 1,
                        "total_pings": 10,
                        "unique_devices": 9,
                    },
                },
            ],
            "metadata": {"h3_resolution": 8},
        }),
    )
    def test_h3_cells_reads_and_filters_hourly_cell_data(self, source, isfile):
        response = self.client.get("/api/h3/cells?date=2026-11-15&hour=0")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(len(body["features"]), 1)
        properties = body["features"][0]["properties"]
        self.assertEqual(properties["h3_index"], "8860884051fffff")
        self.assertEqual(properties["total_pings"], 12)
        self.assertEqual(properties["unique_devices"], 12)
        self.assertEqual(body["metadata"]["h3_resolution"], 8)

    def test_h3_cells_rejects_invalid_hour(self):
        response = self.client.get("/api/h3/cells?hour=24")

        self.assertEqual(response.status_code, 400)
        self.assertIn("0 to 23", response.get_json()["error"])

    @patch("api.app.os.path.isfile", return_value=False)
    def test_h3_cells_reports_missing_processed_artifact(self, isfile):
        response = self.client.get("/api/h3/cells")

        self.assertEqual(response.status_code, 503)
        self.assertIn("aggregate_h3_traffic.py", response.get_json()["error"])

    @patch("api.app._query_rows")
    def test_window_summary_rejects_daily_filters(self, query_rows):
        response = self.client.get(
            "/api/overlap/summary?start_date=2026-11-15&end_date=2026-11-15"
        )

        self.assertEqual(response.status_code, 400)
        query_rows.assert_not_called()

    @patch("api.app._query_rows", return_value=[])
    def test_window_summary_reads_configured_mart(self, query_rows):
        response = self.client.get("/api/overlap/summary")

        self.assertEqual(response.status_code, 200)
        self.assertIn("not evidence of sales cannibalization", response.get_json()["interpretation"])
        self.assertIn("MART_CANNIBALIZATION_SUMMARY", query_rows.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
