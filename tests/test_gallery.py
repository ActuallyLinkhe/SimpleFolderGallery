import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from sfg import media, scanner, platform
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSizeF


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_natural_sort(self):
        self.assertEqual(sorted(['page10', 'page2', 'page1'], key=scanner.natural), ['page1', 'page2', 'page10'])

    def test_folder_sort(self):
        names = ['Other', '[10] Ten', '[02-1] Extra', '[02] Two']
        self.assertEqual(sorted(names, key=scanner.folder_key), ['[02] Two', '[02-1] Extra', '[10] Ten', 'Other'])

    def test_page_sort(self):
        names = list(map(Path, ['page_10.png', 'cover.png', 'page_2.png']))
        self.assertEqual([p.name for p in sorted(names, key=scanner.page_key)], ['page_2.png', 'page_10.png', 'cover.png'])

    def test_media_detection(self):
        for ext in ('mp4','m4v','mkv','webm','mov','avi','wmv','mpeg','mpg'):
            with self.subTest(ext=ext):
                self.assertTrue(media.is_video(Path('sample.' + ext.upper())))
        self.assertTrue(media.is_pdf(Path('sample.PDF')))
        self.assertTrue(media.is_psd(Path('sample.PSD')))
        for ext in ('gif','webp','png','apng'):
            self.assertTrue(media.animation_candidate(Path('sample.' + ext)))
        self.assertFalse(media.is_video(Path('sample.png')))

    def test_scan_order_and_initial_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('root.png','[02] Two/page_10.png','[02] Two/page_2.png','[01] One/a.psd','[01] One/ignore.txt'):
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.touch()
            target = root / '[02] Two/page_10.png'
            pages, groups, index, issues, passwords = scanner.scan_folder(root, {'png'}, target, threading.Event(), None)
            self.assertEqual([p.path.name for p in pages], ['root.png','a.psd','page_2.png','page_10.png'])
            self.assertEqual(index, 3)
            self.assertEqual([(p.group, p.local, p.total, p.pdf_page) for p in pages],
                             [(0, 1, 1, None), (1, 1, 1, None), (2, 1, 2, None), (2, 2, 2, None)])
            self.assertEqual([g[1] for g in groups], [0,1,2])
            self.assertEqual(issues, {})
            self.assertEqual(passwords, {})

    def test_cancelled_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            cancelled = threading.Event()
            cancelled.set()
            self.assertIsNone(scanner.scan_folder(Path(tmp), {'png'}, None, cancelled, None))

    def test_pdf_virtual_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'book.pdf').touch()
            with patch.object(scanner, 'pdf_page_count', return_value=(3, QPdfDocument.Error.None_)):
                pages, groups, _, issues, _ = scanner.scan_folder(root, {'png'}, None, threading.Event(), None)
            self.assertEqual([p.pdf_page for p in pages], [0,1,2])
            self.assertEqual(groups, [('book.pdf', 0)])
            self.assertFalse(issues)

    def test_password_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'a.pdf'
            p.write_bytes(b'example')
            key = media.password_key(p)
            q = p.rename(p.with_name('b.pdf'))
            self.assertEqual(media.password_key(q), key)
            q.write_bytes(b'changed')
            self.assertNotEqual(media.password_key(q), key)

    def test_pdf_render_dimensions(self):
        from unittest.mock import Mock
        doc = Mock()
        doc.pageCount.return_value = 1
        doc.pagePointSize.return_value = QSizeF(72, 144)
        size = media.pdf_render_size(doc, 0)
        self.assertEqual((size.width(), size.height()), (300,600))
        self.assertIsNone(media.pdf_render_size(doc, 1))
        doc.pagePointSize.return_value = QSizeF(7200,3600)
        size = media.pdf_render_size(doc, 0)
        self.assertEqual((size.width(), size.height()), (8192,4096))

    def test_pdf_cache_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'book.pdf'
            p.touch()
            error = QPdfDocument.Error.None_
            with patch.object(media, 'QPdfDocument') as factory:
                from unittest.mock import Mock
                factory.Error.None_ = error
                docs = [Mock() for _ in range(4)]
                for doc in docs:
                    doc.load.return_value = error
                factory.side_effect = docs
                cache = media.PdfDocumentCache()
                try:
                    self.assertIs(cache.get(p, None, 1), docs[0])
                    self.assertIs(cache.get(p, None, 1), docs[0])
                    self.assertIs(cache.get(p, 'password', 1), docs[1])
                    docs[0].close.assert_called_once()
                    self.assertIs(cache.get(p, 'password', 2), docs[2])
                    p.write_bytes(b'changed')
                    self.assertIs(cache.get(p, 'password', 2), docs[3])
                finally:
                    cache.clear()
                for doc in docs:
                    doc.close.assert_called_once()

    def test_memory_fallback(self):
        with patch.object(sys, 'platform', 'linux'):
            self.assertEqual(platform.memory_budget(), 256 * platform.MIB)

    def test_memory_budget_bounds(self):
        self.assertGreaterEqual(platform.memory_budget(), 0)
        self.assertLessEqual(platform.memory_budget(), platform.MAX_CACHE)


if __name__ == '__main__':
    unittest.main()
