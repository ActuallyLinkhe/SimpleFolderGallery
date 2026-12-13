import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from sfg.models import Page


class PageTests(unittest.TestCase):
    def test_page_fields(self):
        page = Page(Path("book.pdf"), 2, 1, 3, 0)
        self.assertEqual((page.path, page.group, page.local, page.total, page.pdf_page),
                         (Path("book.pdf"), 2, 1, 3, 0))

    def test_immutable_and_slotted(self):
        page = Page(Path("image.png"), 0, 1, 1, None)
        with self.assertRaises(FrozenInstanceError):
            page.local = 2
        self.assertFalse(hasattr(page, "__dict__"))
