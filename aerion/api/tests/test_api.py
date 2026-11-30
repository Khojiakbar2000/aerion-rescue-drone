import unittest

from fastapi.testclient import TestClient

from app.main import app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_reports_clean_local_video_and_runtime_device(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ready")
        self.assertTrue(body["model"])
        self.assertTrue(body["video"])
        self.assertEqual(body["footage_source"], "Pexels wooded-trail search scenario")
        self.assertFalse(body["legacy_demo_eligible_for_evaluation"])

    def test_video_endpoint_serves_clean_mp4(self):
        response = self.client.get("/api/video")
        self.assertEqual(response.status_code, 200)
        self.assertIn("video/mp4", response.headers["content-type"])
        self.assertGreater(len(response.content), 1000)

    def test_annotated_rendered_demo_score_is_retired(self):
        response = self.client.post("/api/evaluate-demo/old-run")
        self.assertEqual(response.status_code, 410)


if __name__ == "__main__":
    unittest.main()
