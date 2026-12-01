import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app import pipeline


class ApiTests(unittest.TestCase):
    def test_upload_returns_numeric_size_without_response_validation_failure(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(pipeline, 'MEDIA', Path(directory)):
            response = self.client.post('/api/video/upload', files={'file': ('clip.mp4', b'upload-regression', 'video/mp4')})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['size_bytes'], len(b'upload-regression'))
            self.assertEqual((Path(directory) / 'search.mp4').read_bytes(), b'upload-regression')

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
