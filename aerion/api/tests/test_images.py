import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from fastapi.testclient import TestClient
from app import images, pipeline
from app.main import app


class FakeDetector:
    device = 'cpu'
    def detect(self, frame, mode, confidence):
        h, w = frame.shape[:2]
        return [pipeline.Detection(w / 4, h / 4, w * .75, h * .75, .82)], 12.5


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.storage = patch.object(pipeline, 'ARTIFACTS', Path(self.directory.name))
        self.storage.start(); self.addCleanup(self.storage.stop)
        self.model = patch.object(pipeline, 'get_pipeline', return_value=FakeDetector())
        self.model.start(); self.addCleanup(self.model.stop)
        self.client = TestClient(app)

    def upload(self, fmt='JPEG', size=(80, 40), **kwargs):
        buffer = io.BytesIO()
        Image.new('RGB', size, (100, 150, 200)).save(buffer, format=fmt, **kwargs)
        extension = {'JPEG':'jpg', 'PNG':'png', 'WEBP':'webp'}[fmt]
        return self.client.post('/api/images/analyze', files={'file':(f'scene.{extension}', buffer.getvalue(), f'image/{fmt.lower()}')})

    def test_formats_and_persistent_history(self):
        for fmt in ['JPEG', 'PNG', 'WEBP']:
            response = self.upload(fmt)
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertEqual(result['person_count'], 1)
            self.assertIsNone(result['geolocation'])
            self.assertFalse(result['saved_to_mission'])
            self.assertEqual(result['detections'][0], dict(id=1, label='person', x1=20., y1=10., x2=60., y2=30., confidence=.82))
            original = self.client.get(result['original_url'])
            annotated = self.client.get(result['annotated_url'])
            self.assertEqual(original.status_code, 200)
            self.assertNotEqual(original.content, annotated.content)
            image_id = result['image_id']
            self.assertTrue(self.client.post(f'/api/images/{image_id}/save').json()['saved_to_mission'])
            self.client.post(f'/api/images/{image_id}/save')
        self.assertEqual(len(self.client.get('/api/images').json()), 3)

    def test_draft_not_in_history(self):
        self.upload()
        self.assertEqual(self.client.get('/api/images').json(), [])

    def test_orientation_and_coordinate_rescaling(self):
        exif = Image.Exif(); exif[274] = 6
        result = self.upload(size=(4000, 1000), exif=exif).json()
        self.assertEqual((result['width'], result['height']), (1000, 4000))
        self.assertEqual((result['inference_width'], result['inference_height']), (768, 3072))
        d = result['detections'][0]
        self.assertEqual([d[k] for k in ['x1','y1','x2','y2']], [250,1000,750,3000])
        saved = Image.open(io.BytesIO(self.client.get(result['original_url']).content))
        self.assertEqual(saved.size, (1000, 4000))

    def test_errors(self):
        for name, data, expected in [('bad.jpg', b'not an image', 400), ('bad.gif', b'GIF89a',415), ('empty.png',b'',400)]:
            response = self.client.post('/api/images/analyze',files={'file':(name,data)})
            self.assertEqual(response.status_code, expected)
            self.assertIsInstance(response.json()['detail'], str)
        with patch.object(images, 'MAX_BYTES', 10):
            self.assertEqual(self.upload().status_code, 413)
        with patch.object(images, 'MAX_PIXELS', 100):
            self.assertEqual(self.upload().status_code, 413)
        self.assertEqual(self.client.post('/api/images/analyze',files={'file':('x.png',b'x')},data={'mode':'wrong'}).status_code,422)
        self.assertEqual(self.client.get('/api/images/invalid/original').status_code,404)
        self.assertEqual(self.client.post('/api/images/'+'a'*32+'/save').status_code,404)

    def test_empty_detection_and_missing_model(self):
        with patch.object(FakeDetector,'detect',return_value=([],1.)):
            self.assertEqual(self.upload().json()['person_count'],0)
        with patch.object(pipeline,'get_pipeline',side_effect=FileNotFoundError()):
            self.assertEqual(self.upload().status_code,503)

    def test_cached_pipeline(self):
        self.model.stop()
        pipeline.get_pipeline.cache_clear()
        try:
            with patch.object(pipeline,'RescuePipeline') as constructor:
                self.assertIs(pipeline.get_pipeline(),pipeline.get_pipeline())
                self.assertEqual(constructor.call_count,1)
        finally:
            pipeline.get_pipeline.cache_clear()
            self.model.start()


if __name__ == '__main__':
    unittest.main()
