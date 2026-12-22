"""Smoke checks for the modular application and the F5 action."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPixmap, QKeySequence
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

    def test_launch_path_dispatch(self):
        with patch.object(self.window, "load_folder") as folder, patch.object(self.window, "open_image") as image:
            self.window.open_launch_path(str(self.root))
            folder.assert_called_once_with(str(self.root), add_recent=False)
            image.assert_not_called()
            target = str(self.root / "image 1.png")
            self.window.open_launch_path(target)
            image.assert_called_once_with(target)

    def test_fixed_transparency_background_state(self):
        w = self.window
        self.assertTrue(w.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertTrue(w.viewer_root.autoFillBackground())
        w.gallery.pix = QPixmap(40, 40)
        w.gallery.pix.fill(Qt.GlobalColor.transparent)
        w.toggle_fixed()
        try:
            self.assertTrue(w.gallery.fixed)
            self.assertFalse(w.viewer_root.autoFillBackground())
            self.assertIn('transparent', w.frame.styleSheet())
        finally:
            w.toggle_fixed()
        self.assertFalse(w.gallery.fixed)
        self.assertTrue(w.viewer_root.autoFillBackground())
        self.assertNotIn('transparent', w.frame.styleSheet())

    def test_fixed_transparency_option(self):
        w = self.window
        self.assertTrue(w.fixed_transparency_action.isChecked())
        w.fixed_transparency_action.setChecked(False)
        self.assertFalse(w.gallery.fixed_transparency)
        self.assertFalse(w.settings.value('fixed_transparency', type=bool))
        w.fixed_transparency_action.setChecked(True)
        self.assertTrue(w.gallery.fixed_transparency)
        self.assertTrue(w.settings.value('fixed_transparency', type=bool))

    def test_fixed_outline_control(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QKeyEvent
        g = self.window.gallery
        g.fixed = True
        press = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier)
        release = QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Control, Qt.KeyboardModifier.NoModifier)
        g.keyPressEvent(press)
        self.assertTrue(g.fixed_outline)
        g.keyReleaseEvent(release)
        self.assertFalse(g.fixed_outline)
        g.fixed = False
        g.keyPressEvent(press)
        self.assertFalse(g.fixed_outline)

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

    def test_zoom_actions_and_limits(self):
        w = self.window
        self.assertFalse(w.zoom_in_action.isEnabled())
        w.gallery.pix = QPixmap(10, 10)
        w.update_image_actions()
        self.assertTrue(w.zoom_in_action.isEnabled())
        w.zoom_in_action.trigger()
        self.assertEqual(w.slider.value(), 110)
        w.zoom_out_action.trigger()
        self.assertEqual(w.slider.value(), 100)
        w.slider.setValue(495)
        w.zoom_in_action.trigger()
        self.assertEqual(w.slider.value(), 500)
        w.slider.setValue(30)
        w.zoom_out_action.trigger()
        self.assertEqual(w.slider.value(), 25)
        w.fixed_mode = True
        try:
            w.step_zoom(1)
            self.assertEqual(w.slider.value(), 25)
        finally:
            w.fixed_mode = False

    def test_arrow_actions_replace_fine_volume(self):
        w = self.window
        self.assertEqual(set(settings.VOLUME_KEYS), {Qt.Key.Key_Up, Qt.Key.Key_Down})
        self.assertTrue(all(not a.isEnabled() for a in w.page_actions))
        w.pages = [Page(self.root / 'a.png', 0, 1, 2, None),
                   Page(self.root / 'b.png', 0, 2, 2, None)]
        w.update_image_actions()
        actions = {a.shortcut().toString(): a for a in w.page_actions}
        with patch.object(w, 'show_page') as show:
            actions['Right'].trigger()
            show.assert_called_once_with(1)
            show.reset_mock()
            w.index = 1
            actions['Left'].trigger()
            show.assert_called_once_with(0)

    def test_middle_mouse_panning_is_reserved(self):
        prefs = self.window.settings
        prefs.setValue('keys/pan', 'Mouse 4')
        prefs.setValue('keys/zoom', 'Middle mouse button')
        prefs.setValue('keys/vertical', 'Meta')
        with patch.object(settings, 'QSettings', return_value=prefs):
            self.window.init_settings()
        self.assertNotIn('pan', self.window.bindings)
        self.assertNotIn('Middle mouse button', settings.BUTTONS)
        self.assertEqual(self.window.bindings['zoom'], settings.DEFAULTS['zoom'])
        self.assertEqual(self.window.bindings['vertical'], 'Meta')

    def test_rebind_navigation_and_play(self):
        w = self.window
        w.bindings.update(forward='Key:68', backward='Key:65', keyboard_play='Key:80', volume_up='Key:85')
        w.refresh_navigation_shortcuts()
        w.refresh_animation_shortcuts()
        self.assertEqual([a.shortcut().toString() for a in w.page_actions], ['A', 'D'])
        self.assertEqual(w.fullscreen_shortcut.key().toString(), 'P')
        self.assertEqual(w.volume_shortcuts[0].key().toString(), 'U')
        with patch.object(w, 'toggle_fullscreen') as fullscreen:
            w.keyboard_play()
            fullscreen.assert_not_called()
        with patch.object(w, 'video', object()), patch.object(w, 'toggle_animation') as play:
            w.keyboard_play()
            play.assert_called_once()

    def test_mouse_navigation_and_video_hit_area(self):
        from PySide6.QtCore import QPointF, QEvent
        from PySide6.QtGui import QMouseEvent
        w = self.window
        g = w.gallery
        g.resize(300, 200)
        g.pix = QPixmap(100, 100)
        g.has_pages = True
        steps, clicks = [], []
        g.step.connect(steps.append)
        g.videoClicked.connect(lambda: clicks.append(True))
        def press(button, x, y):
            pos = QPointF(x, y)
            g.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, pos, pos, button, button, Qt.KeyboardModifier.NoModifier))
        # Avoid actual playback/navigation while testing the canvas signals.
        g.step.disconnect(w.navigate_page)
        g.videoClicked.disconnect(w.toggle_animation)
        with patch.object(w, 'video', object()):
            press(Qt.MouseButton.LeftButton, 150, 100)
            press(Qt.MouseButton.LeftButton, 5, 100)
            press(Qt.MouseButton.RightButton, 150, 100)
            g.mouse_click_navigation = False
            press(Qt.MouseButton.LeftButton, 5, 100)
            press(Qt.MouseButton.RightButton, 150, 100)
            press(Qt.MouseButton.LeftButton, 150, 100)
            press(Qt.MouseButton.ForwardButton, 5, 100)
            press(Qt.MouseButton.BackButton, 5, 100)
        self.assertEqual(clicks, [True, True])
        self.assertEqual(steps, [1, -1, 1, -1])

    def test_new_binding_validation(self):
        self.assertTrue(settings.valid_binding('forward', 'Key:' + str(int(Qt.Key.Key_F4))))
        self.assertFalse(settings.valid_binding('forward', 'Key:' + str(int(Qt.Key.Key_F5))))
        self.assertTrue(settings.valid_binding('mouse_forward', 'Mouse 5'))
        self.assertFalse(settings.valid_binding('mouse_forward', 'Key:65'))
        self.assertFalse(settings.valid_binding('keyboard_play', 'Mouse 4'))

    def test_drop_folder_and_file(self):
        from PySide6.QtCore import QMimeData, QUrl
        from unittest.mock import Mock
        folder = self.root / 'nested'
        folder.mkdir()
        image = folder / 'a.png'
        pixmap = QPixmap(10, 10)
        pixmap.fill(Qt.GlobalColor.white)
        self.assertTrue(pixmap.save(str(image), 'PNG'))
        w = self.window
        def event_for(urls):
            mime = QMimeData()
            mime.setUrls(urls)
            event = Mock()
            event.mimeData.return_value = mime
            return event
        event = event_for([QUrl('https://example.com/a.png'), QUrl.fromLocalFile(str(folder))])
        w.dragEnterEvent(event)
        event.accept.assert_called_once()
        with patch.object(w, 'load_folder') as load:
            w.dropEvent(event)
            load.assert_called_once_with(folder.as_posix(), add_recent=False)
        with patch.object(w, 'open_image') as open_image:
            w.dropEvent(event_for([QUrl.fromLocalFile(str(image))]))
            open_image.assert_called_once_with(image.as_posix())
        invalid = event_for([QUrl('https://example.com/a.png')])
        w.dropEvent(invalid)
        invalid.ignore.assert_called_once()
        w.fixed_mode = True
        try:
            self.assertIsNone(w.dropped_path(event))
        finally:
            w.fixed_mode = False

    def test_zoom_menu_labels(self):
        w = self.window
        self.assertEqual(w.zoom_in_action.text(), 'Zoom in\tCtrl +')
        self.assertEqual(w.zoom_out_action.text(), 'Zoom out\tCtrl -')
        self.assertEqual([k.toString() for k in w.zoom_in_action.shortcuts()], ['Ctrl++', 'Ctrl+='])
        self.assertEqual(w.zoom_out_action.shortcut().toString(), 'Ctrl+-')

    def test_default_space_behavior(self):
        w = self.window
        self.assertEqual(w.fullscreen_shortcut.key(), QKeySequence(Qt.Key.Key_Space))
        with patch.object(w, 'toggle_fullscreen') as fullscreen:
            w.keyboard_play()
            with patch.object(w, 'animation_durations', [100, 100]), patch.object(w, 'animation_playing', True), patch.object(w, 'update_play_button'), patch.object(w, 'resume_animation_timer'):
                w.keyboard_play()
                self.assertFalse(w.animation_playing)
                w.keyboard_play()
                self.assertTrue(w.animation_playing)
            with patch.object(w, 'video', object()), patch.object(w, 'toggle_animation') as playback:
                w.keyboard_play()
                playback.assert_called_once()
            fullscreen.assert_not_called()
