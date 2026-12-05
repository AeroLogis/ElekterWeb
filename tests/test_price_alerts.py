import unittest
from datetime import datetime, timedelta, timezone

from scripts.check_price_alerts import current_price_point, price_to_cents, should_notify


class PriceAlertTests(unittest.TestCase):
    def test_price_conversion_matches_displayed_cents_with_vat(self):
        self.assertAlmostEqual(price_to_cents(100), 12.4)

    def test_current_price_point_accepts_millisecond_timestamps(self):
        interval_start = datetime(2026, 12, 5, 12, 15, tzinfo=timezone.utc)
        point = current_price_point(
            [{"timestamp": interval_start.timestamp() * 1000, "price": 100}],
            interval_start + timedelta(seconds=1),
        )

        self.assertEqual(point["start"], interval_start)
        self.assertAlmostEqual(point["price_cents"], 12.4)

    def test_only_notifies_for_a_new_interval_strictly_below_threshold(self):
        interval_start = datetime(2026, 12, 5, 12, 15, tzinfo=timezone.utc)
        alert = {
            "armed": True,
            "thresholdCents": 10,
            "armedAt": interval_start - timedelta(minutes=1),
        }

        self.assertTrue(should_notify(
            alert, {"start": interval_start, "price_cents": 9.99}
        ))
        self.assertFalse(should_notify(
            alert, {"start": interval_start, "price_cents": 10}
        ))

    def test_does_not_notify_for_interval_that_started_before_arming(self):
        interval_start = datetime(2026, 12, 5, 12, 15, tzinfo=timezone.utc)
        alert = {
            "armed": True,
            "thresholdCents": 10,
            "armedAt": interval_start + timedelta(seconds=1),
        }

        self.assertFalse(should_notify(
            alert, {"start": interval_start, "price_cents": 5}
        ))

    def test_disarmed_or_invalid_alert_is_ignored(self):
        point = {
            "start": datetime(2026, 12, 5, 12, 15, tzinfo=timezone.utc),
            "price_cents": 5,
        }

        self.assertFalse(should_notify({"armed": False}, point))
        self.assertFalse(should_notify({
            "armed": True,
            "thresholdCents": float("nan"),
            "armedAt": point["start"] - timedelta(minutes=1),
        }, point))


if __name__ == "__main__":
    unittest.main()
