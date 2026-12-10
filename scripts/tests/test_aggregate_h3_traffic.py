import unittest

import pandas as pd

from scripts.aggregate_h3_traffic import validate_gps


def gps_rows(**overrides):
    row = {
        "DeviceID": "DEV000001",
        "Latitude": "18.507781",
        "Longitude": "73.923117",
        "Timestamp": "2026-11-15 00:00:01",
        "Location_Type": "Residential",
    }
    row.update(overrides)
    return pd.DataFrame([row])


class ValidateGpsTests(unittest.TestCase):
    def test_accepts_valid_source_row_and_parses_timestamp(self):
        validated = validate_gps(gps_rows())

        self.assertEqual(len(validated), 1)
        self.assertEqual(validated.loc[0, "Latitude"], 18.507781)
        self.assertEqual(
            validated.loc[0, "Timestamp"], pd.Timestamp("2026-11-15 00:00:01")
        )

    def test_rejects_out_of_range_coordinates(self):
        with self.assertRaisesRegex(ValueError, "invalid coordinates"):
            validate_gps(gps_rows(Latitude="91"))

    def test_rejects_duplicate_device_timestamp_records(self):
        repeated = pd.concat([gps_rows(), gps_rows()], ignore_index=True)

        with self.assertRaisesRegex(ValueError, "duplicate device/timestamp"):
            validate_gps(repeated)

    def test_rejects_missing_required_columns(self):
        with self.assertRaisesRegex(ValueError, "missing columns"):
            validate_gps(gps_rows().drop(columns=["Longitude"]))


if __name__ == "__main__":
    unittest.main()
