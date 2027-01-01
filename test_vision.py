import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from PIL import Image
import desktop, places, vision


class TestVision(unittest.TestCase):
    def test_request_and_parsing(self):
        answer = dict(responses=[dict(landmarkAnnotations=[dict(description='Tor', score=.9, locations=[dict(latLng=dict(latitude=52.5, longitude=13.4))])],
                                      textAnnotations=[dict(description='Weimar\n12 km\nEXIT 4')])])
        seen = {}

        def opener(request, timeout):
            seen['key'] = request.get_header('X-goog-api-key')
            seen['url'] = request.full_url
            return io.BytesIO(json.dumps(answer).encode())
        result = vision.annotate('AAAA', 'k', opener)
        self.assertEqual(seen, dict(key='k', url=vision.URL))
        self.assertEqual(vision.landmark(result), ('Tor', 52.5, 13.4))
        self.assertEqual(vision.sign_lines(result), ['Weimar'])

    def test_only_without_gps_and_confirmed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/'F').mkdir()
            Image.new('RGB', (64, 64)).save(root/'F'/'a.jpg')
            found = dict(landmarkAnnotations=[dict(description='Tor', score=.9, locations=[dict(latLng=dict(latitude=52.5, longitude=13.4))])])
            with patch.object(desktop, 'CONFIG', root/'p.json'), patch.object(desktop, 'window', Mock(), create=True), \
                    patch.object(vision, 'annotate', return_value=found) as call, patch.object(places, 'lookup', return_value='Berlin'):
                app = desktop.Studio()
                app.scan(str(root/'F'), '', True, False)
                self.assertTrue(app.ai_places()['error'])
                app.set_key('geheim')
                result = app.ai_places()
                self.assertEqual(result['suggestions'][0]['city'], 'Berlin')
                self.assertEqual(app.apply_places([0], []), {0: 'Berlin'})
                self.assertEqual(app.ai_places()['suggestions'], [])
                self.assertEqual(call.call_count, 1)
