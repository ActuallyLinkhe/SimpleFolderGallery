import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PIL import Image
from PySide6.QtWidgets import QApplication
from sfg import media


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_indexing_does_not_open_files(self):
        with patch.object(media, 'QImageReader') as reader, patch.object(media.Image, 'open') as pillow:
            for ext in ('PNG', 'PSD', 'PDF', 'APNG', 'MP4'):
                self.assertTrue(media.indexed_media(Path('missing.' + ext), {'png'}))
            self.assertFalse(media.indexed_media(Path('missing.txt'), {'png'}))
            reader.assert_not_called()
            pillow.assert_not_called()

    def test_static_decode_and_estimate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.png'
            Image.new('RGBA', (12, 8), (20, 40, 60, 128)).save(path)
            self.assertTrue(media.can_open_media(path))
            self.assertEqual(media.decode_estimate(path, None), 12 * 8 * 16)
            image, reason = media.decode_image(path)
            self.assertFalse(image.isNull())
            self.assertEqual((image.width(), image.height()), (12, 8))
            self.assertEqual(image.pixelColor(0, 0).getRgb(), (20, 40, 60, 128))
            self.assertEqual(reason, '')

    def test_unreadable_static_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'broken.png'
            path.write_bytes(b'not an image')
            self.assertFalse(media.can_open_media(path))
            image, reason = media.decode_image(path)
            self.assertTrue(image.isNull())
            self.assertTrue(reason)

    def test_rgba_image_owns_pixels(self):
        with Image.new('RGBA', (3, 2), (10, 20, 30, 40)) as source:
            image = media.rgba_image(source)
        self.assertEqual(image.pixelColor(0, 0).getRgb(), (10, 20, 30, 40))
