"""Smoke checks for the modular application and the F5 action."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from sfg import settings
from sfg.models import Page
from sfg.window import Window


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        prefs = QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat)
        with patch.object(settings, 'QSettings', return_value=prefs):
            self.window = Window()
        self.addCleanup(self.window.pool.shutdown)
        self.addCleanup(self.window.close)

    def test_empty_window_and_reload_shortcut(self):
        self.assertEqual(self.window.windowTitle(), 'Simple Folder Gallery')
        self.assertFalse(self.window.reload_folder_action.isEnabled())
        self.assertEqual(self.window.reload_folder_action.shortcut().toString(), 'F5')
        with patch.object(self.window, 'load_folder') as load:
            self.window.reload_current_folder()
            load.assert_not_called()

    def test_reload_preserves_page_identity(self):
        page = Page(self.root / 'book.pdf', 0, 2, 3, 1)
        self.window.parent_path = str(self.root)
        self.window.pages = [Page(page.path, 0, 1, 3, 0), page]
        self.window.index = 1
        with patch.object(self.window, 'load_folder') as load:
            self.window.reload_current_folder()
            load.assert_called_once_with(str(self.root), refreshing=True,
                                         restore_page=page, restore_index=1)
