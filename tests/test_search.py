import unittest
from pathlib import Path
from PySide6.QtCore import Qt
from sfg.models import Page
from sfg.search import SearchModel, file_rows, folder_rows


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.pages = [Page(Path('a/One.png'), 0, 1, 2, None),
                      Page(Path('a/Two.png'), 0, 2, 2, None),
                      Page(Path('a/Book.pdf'), 1, 1, 2, 0),
                      Page(Path('a/Book.pdf'), 1, 2, 2, 1),
                      Page(Path('b/Other.pdf'), 2, 1, 1, 0)]
        self.entries = [('a', 0), ('a/Book.pdf', 2), ('b/Other.pdf', 4)]
        self.model = SearchModel(file_rows(self.pages, self.entries))

    def visible(self):
        return [self.model.index(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(self.model.rowCount())]

    def test_pdf_deduplication_and_order(self):
        self.assertEqual(self.visible(), [0, 1, 2, 4])

    def test_physical_scope(self):
        self.model.filter('', 0)
        self.assertEqual(self.visible(), [0, 1, 2])

    def test_virtual_and_pdf_only_scopes(self):
        for scope, expected in [(1, [2]), (2, [4])]:
            self.model.filter('', scope)
            self.assertEqual(self.visible(), expected)

    def test_filename_filter_and_clear(self):
        self.model.filter(' BOOK ')
        self.assertEqual(self.visible(), [2])
        self.model.filter('missing')
        self.assertEqual(self.visible(), [])
        self.model.filter('')
        self.assertEqual(self.visible(), [0, 1, 2, 4])

    def test_combined_scope_and_query(self):
        self.model.filter('other', 0)
        self.assertEqual(self.visible(), [])
        self.model.filter('other', 2)
        self.assertEqual(self.visible(), [4])

    def test_selection_mapping(self):
        self.model.filter('pdf')
        self.assertEqual(self.model.index_for_page(4).row(), 1)
        self.assertFalse(self.model.index_for_page(0).isValid())

    def test_folder_search(self):
        self.model = SearchModel(folder_rows(self.entries))
        self.model.filter('BOOK')
        self.assertEqual(self.visible(), [2])

    def test_display_and_tooltip(self):
        index = self.model.index(2, 0)
        self.assertEqual(index.data(), 'Book.pdf — a/Book.pdf — #3')
        self.assertIn('Overall page: 3', index.data(Qt.ItemDataRole.ToolTipRole))
