import unittest

from app.evaluation import _detection_metrics, _tracking_metrics
from app.pipeline import (ByteTrack, Detection, RescuePipeline, TemporalConfidence,
                          localize_pixel, serialize_detection)


class LocalizationTests(unittest.TestCase):
    def test_serialized_candidate_keeps_calculated_position(self):
        detection = Detection(0, 0, 10, 20, 0.8, north_m=12.5, east_m=-7.0)
        row = serialize_detection(detection, 1.25, {"north_m": -28, "east_m": -35,
                                                   "telemetry_source": "simulated"})
        self.assertEqual((row["north_m"], row["east_m"]), (12.5, -7.0))
        self.assertEqual((row["telemetry_source"], row["timestamp_s"]), ("simulated", 1.25))

    def setUp(self):
        self.telemetry = {"north_m": 12.0, "east_m": -4.0, "altitude_m": 30.0,
                          "heading_deg": 0.0, "telemetry_source": "simulated"}

    def test_principal_point_intersects_under_drone(self):
        value = localize_pixel(320, 240, 640, 480, self.telemetry)
        self.assertAlmostEqual(value["north_m"], 12.0, places=5)
        self.assertAlmostEqual(value["east_m"], -4.0, places=5)
        self.assertGreater(value["uncertainty_m"], 0)
        self.assertEqual(value["telemetry_source"], "simulated")

    def test_pixel_axes_and_heading_rotate_to_north_east(self):
        center = localize_pixel(320, 240, 640, 480, self.telemetry)
        right = localize_pixel(420, 240, 640, 480, self.telemetry)
        top = localize_pixel(320, 140, 640, 480, self.telemetry)
        self.assertGreater(right["east_m"], center["east_m"])
        self.assertGreater(top["north_m"], center["north_m"])
        self.telemetry["heading_deg"] = 90
        turned = localize_pixel(420, 240, 640, 480, self.telemetry)
        self.assertLess(turned["north_m"], center["north_m"])
        self.assertAlmostEqual(turned["east_m"], center["east_m"], places=5)

    def test_attitude_and_invalid_rays(self):
        tilted = {**self.telemetry, "pitch_deg": 8.0}
        point = localize_pixel(320, 240, 640, 480, tilted)
        self.assertIsNotNone(point)
        self.assertNotAlmostEqual(point["north_m"], tilted["north_m"])
        self.assertIsNone(localize_pixel(320, 240, 640, 480, {**self.telemetry, "altitude_m": -1}))


class TrackingTests(unittest.TestCase):
    def test_bytetrack_persists_through_short_occlusion_and_keeps_trail(self):
        tracker = ByteTrack(buffer=8)
        first = Detection(10, 10, 40, 80, .9)
        tracker.update([first], (100, 100))
        track_id = first.track_id
        second = Detection(12, 10, 42, 80, .8)
        tracker.update([second], (100, 100))
        tracker.update([], (100, 100))
        third = Detection(15, 10, 45, 80, .7)
        tracker.update([third], (100, 100))
        self.assertEqual(third.track_id, track_id)
        self.assertEqual(third.hits, 3)
        self.assertEqual(len(third.image_history), 3)
        self.assertEqual(tracker.lifecycle[track_id], "tracked")

    def test_weighted_merge_collapses_overlapping_tile_predictions(self):
        merged = RescuePipeline._weighted_box_merge([
            Detection(1, 2, 21, 42, .8), Detection(2, 2, 22, 42, .6),
            Detection(80, 3, 95, 30, .7)], .5)
        self.assertEqual(len(merged), 2)
        self.assertGreater(merged[0].x1, 1)
        self.assertLess(merged[0].x1, 2)
        self.assertEqual(merged[0].confidence, .8)

    def test_temporal_filter_uses_track_association(self):
        temporal = TemporalConfidence()
        one = Detection(0, 0, 10, 20, .6, track_id=7)
        two = Detection(1, 0, 11, 20, .8, track_id=7)
        self.assertEqual(temporal.apply([one])[0].track_state, "tentative")
        result = temporal.apply([two])[0]
        self.assertEqual(result.track_state, "confirmed")
        self.assertAlmostEqual(result.confidence, .71)


class EvaluationTests(unittest.TestCase):
    def test_detection_precision_recall_f1_and_map(self):
        rows = [{"ground_truth": [{"bbox": [0, 0, 10, 10]}],
                 "predictions": [{"bbox": [0, 0, 10, 10], "confidence": .9},
                                 {"bbox": [20, 20, 30, 30], "confidence": .8}]}]
        value = _detection_metrics(rows, .25)
        self.assertEqual((value["true_positives"], value["false_positives"], value["false_negatives"]), (1, 1, 0))
        self.assertAlmostEqual(value["precision"], .5)
        self.assertAlmostEqual(value["recall"], 1)
        self.assertAlmostEqual(value["f1"], 2/3)
        self.assertGreater(value["map50"], .5)

    def test_identity_switch_counted_for_same_ground_truth_track(self):
        truth = {"bbox": [0, 0, 10, 10], "track_id": 3}
        rows = [
            {"video": "a", "predictions": [{"bbox": [0, 0, 10, 10], "track_id": 2}], "ground_truth": [truth]},
            {"video": "a", "predictions": [{"bbox": [0, 0, 10, 10], "track_id": 2}], "ground_truth": [truth]},
            {"video": "a", "predictions": [{"bbox": [0, 0, 10, 10], "track_id": 9}], "ground_truth": [truth]},
            {"video": "b", "predictions": [{"bbox": [0, 0, 10, 10], "track_id": 1}], "ground_truth": [truth]},
        ]
        value = _tracking_metrics(rows)
        self.assertEqual(value["identity_switches"], 1)
        self.assertAlmostEqual(value["tracking_stability_pct"], 50.0)

    def test_identity_metrics_are_omitted_without_ground_truth_ids(self):
        rows = [{"video": "a", "predictions": [], "ground_truth": [{"bbox": [0, 0, 1, 1]}]}]
        value = _tracking_metrics(rows)
        self.assertIsNone(value["identity_switches"])
        self.assertFalse(value["identity_metrics_available"])


if __name__ == "__main__":
    unittest.main()
