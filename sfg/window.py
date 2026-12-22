"""Window for Simple Folder Gallery."""
import math
import os
import shutil
import sys
from PySide6.QtCore import QEvent, QPointF, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QAction, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from collections import OrderedDict
from pathlib import Path
from sfg.cache import CacheMixin, DecodePool, memory_budget
from sfg.dialogs import notice, show_about
from sfg.folders import FolderMixin
from sfg.media import animation_candidate, is_video
from sfg.platform import PlatformMixin, boundary_beep
from sfg.playback import PlaybackMixin
from sfg.settings import SettingsMixin
from sfg.titlebar import TitleBar
from sfg.viewer import Gallery
from sfg.window_dialogs import DialogMixin


class Window(QMainWindow, PlaybackMixin, CacheMixin, PlatformMixin, DialogMixin, FolderMixin, SettingsMixin):
    scan_finished = Signal(int, object)

    password_requested = Signal(int, object)

    def __init__(self, launch_image=None):
        super().__init__()
        self.fixed_mode = False
        # Qt requires the alpha-capable native surface before the first show.
        # Normal and fullscreen modes still paint opaque backgrounds.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle('Simple Folder Gallery')
        self.resize(500, 500)
        self.pages = []
        self.parent_path = None
        self.index = 0
        self.generation = 0
        self.cache = OrderedDict()
        self.skipped = set()
        self.pending = {}
        self.pool = DecodePool()
        self.cache_budget = memory_budget()
        self.memory_timer = QTimer(self)
        self.memory_timer.setInterval(5000)
        self.memory_timer.timeout.connect(self.refresh_memory_budget)
        self.memory_timer.start()
        self.closing = False
        self.scan_cancel = None
        self.issues = {}
        self.pdf_passwords = {}
        self.password_requested.connect(self.handle_password_request, Qt.ConnectionType.QueuedConnection)
        self.scan_finished.connect(self.folder_scanned, Qt.ConnectionType.QueuedConnection)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setAcceptDrops(True)
        self.init_settings()
        self.frame = QWidget()
        self.frame.setObjectName("windowFrame")
        self.setCentralWidget(self.frame)
        self.frame_layout = QVBoxLayout(self.frame)
        self.frame_layout.setSpacing(0)
        self.frame_layout.setContentsMargins(1, 1, 1, 1)
        root = QWidget()
        root.setObjectName("galleryRoot")
        root.setAutoFillBackground(True)
        self.viewer_root = root
        layout = QVBoxLayout(root)
        layout.setContentsMargins(8, 8, 8, 8)
        self.viewer_layout = layout
        self.gallery = Gallery()
        self.gallery.fixed_transparency = self.settings.value('fixed_transparency', True, type=bool)
        self.gallery.bindings = self.bindings
        self.gallery.mouse_click_navigation = self.mouse_click_navigation
        self.gallery.videoClicked.connect(self.toggle_animation)
        layout.addWidget(self.gallery, 1)
        self.init_playback(root, layout)
        self.bottom_bar = QWidget(root)
        bottom = QHBoxLayout(self.bottom_bar)
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(5)
        layout.addWidget(self.bottom_bar)
        self.status = QLabel('')
        self.current_count = QLabel('')
        self.overall_count = QLabel('')
        self.current_count.setContentsMargins(0, 0, 10, 0)
        self.overall_count.setContentsMargins(0, 0, 10, 0)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.current_count)
        bottom.addWidget(self.overall_count)
        self.zoom_group = QWidget()
        zoom_row = QHBoxLayout(self.zoom_group)
        zoom_row.setContentsMargins(0, 0, 0, 0)
        zoom_row.setSpacing(5)
        zoom_row.addWidget(QLabel('Zoom'))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(25, 500)
        self.slider.setValue(100)
        self.slider.setFixedWidth(120)
        self.slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        zoom_row.addWidget(self.slider)
        self.size = QLabel('100%')
        self.size.setFixedWidth(42)
        zoom_row.addWidget(self.size)
        bottom.addWidget(self.zoom_group)
        self.reset = QPushButton('Fit')
        self.reset.setStyleSheet('padding: 1px 8px;')
        bottom.addWidget(self.reset)
        self.reset.clicked.connect(self.fit)
        self.bottom_layout = bottom
        self.bottom_bar.setFixedHeight(max(
            self.reset.sizeHint().height(),
            self.zoom_group.sizeHint().height(),
            self.status.sizeHint().height()
        ))
        self.bottom_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.bottom_items = [
            self.status,
            self.reset,
            self.zoom_group,
            self.overall_count,
            self.current_count
        ]
        self.title_bar = TitleBar(self)
        self.frame_layout.addWidget(self.title_bar)
        separator = QWidget(self.frame)
        separator.setFixedHeight(1)
        separator.setStyleSheet("background-color: #414141;")
        self.separator = separator
        self.frame_layout.addWidget(separator)
        self.frame_layout.addWidget(root, 1)
        self.sync_frame()
        bar = self.title_bar.bar
        opened = bar.addMenu('File')
        self.open_action = opened.addAction('Open parent folder…', self.open_folder)
        self.close_action = opened.addAction('Close parent folder', self.close_folder)
        self.reopen_action = opened.addAction('Reopen last folder', self.reopen_last_folder)
        self.reload_folder_action = opened.addAction('Reload current folder', self.reload_current_folder)
        for action, sequence in (
            (self.open_action, 'Ctrl+O'),
            (self.close_action, 'Ctrl+W'),
            (self.reopen_action, 'Ctrl+Shift+T'),
            (self.reload_folder_action, 'F5')
        ):
            action.setShortcut(QKeySequence(sequence))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.setAutoRepeat(False)
            self.addAction(action)
        self.close_action.setEnabled(False)
        self.reload_folder_action.setEnabled(False)
        opened.addSeparator()
        self.recent_menu = opened.addMenu('Recent folders')
        self.recent_actions = []
        self.refresh_recent()
        opened.addSeparator()
        self.copy_clipboard_action = opened.addAction('Copy to clipboard', self.copy_to_clipboard)
        self.copy_clipboard_action.setEnabled(False)
        self.register_menu_shortcut(self.copy_clipboard_action, 'Ctrl+C')
        self.explorer_action = opened.addAction('Open in Explorer', self.open_in_explorer)
        self.explorer_action.setEnabled(False)
        view = bar.addMenu('View')
        self.folder_menu = view.addAction('Folders…', self.choose_folder)
        self.folder_menu.setEnabled(False)
        self.files_action = view.addAction('Files…', self.choose_file)
        self.files_action.setEnabled(False)
        self.jump_action = view.addAction('Jump to…', self.jump)
        self.jump_action.setEnabled(False)
        self.issues_action = view.addAction('Unreadable files…', self.show_issues)
        self.issues_action.setEnabled(False)
        view.addSeparator()
        self.fullscreen_action = view.addAction('Toggle fullscreen\tEnter', self.toggle_fullscreen)
        self.fixed_action = view.addAction('Toggle fixed image', self.toggle_fixed)
        self.register_menu_shortcut(self.fixed_action, 'F11')
        self.zoom_in_action = view.addAction('Zoom in\tCtrl +', lambda: self.step_zoom(1))
        self.zoom_out_action = view.addAction('Zoom out\tCtrl -', lambda: self.step_zoom(-1))
        self.zoom_in_action.setShortcuts([QKeySequence('Ctrl++'), QKeySequence('Ctrl+=')])
        self.zoom_out_action.setShortcut(QKeySequence('Ctrl+-'))
        for action in (self.zoom_in_action, self.zoom_out_action):
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.setAutoRepeat(True)
            self.addAction(action)
        self.page_actions = []
        for key, direction in (('backward', -1), ('forward', 1)):
            action = QAction('Next page' if direction > 0 else 'Previous page', self)
            self.addAction(action)
            action.setShortcut(QKeySequence())
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.setAutoRepeat(True)
            action.triggered.connect(lambda checked=False, d=direction: self.navigate_page(d))
            self.page_actions.append(action)
        self.reset_zoom_action = view.addAction('Reset zoom level', self.fit)
        self.reset_zoom_action.setShortcut(QKeySequence('Ctrl+R'))
        self.reset_zoom_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        self.reset_zoom_action.setAutoRepeat(False)
        self.addAction(self.reset_zoom_action)
        settings = bar.addMenu('Options')
        reload = settings.addAction('Reload last opened folder on startup')
        reload.setCheckable(True)
        reload.setChecked(self.settings.value('reload', False, type=bool))
        reload.toggled.connect(lambda v: self.settings.setValue('reload', v))
        self.update_check_action = settings.addAction('Check for updates on startup')
        self.update_check_action.setCheckable(True)
        self.update_check_action.setChecked(self.settings.value('updates/enabled', True, type=bool))
        self.update_check_action.toggled.connect(lambda v: self.settings.setValue('updates/enabled', v))
        self.addAction(self.update_check_action)
        self.fixed_transparency_action = settings.addAction('Transparent background in Fixed Image mode')
        self.fixed_transparency_action.setCheckable(True)
        self.fixed_transparency_action.setChecked(self.gallery.fixed_transparency)
        self.fixed_transparency_action.toggled.connect(self.set_fixed_transparency)
        self.addAction(self.fixed_transparency_action)
        self.keybinds_action = settings.addAction('Keybinds…', self.keybinds)
        settings.addAction('Clear saved PDF passwords…', self.clear_pdf_passwords)
        settings.addSeparator()
        self.save_copy_action = settings.addAction('Save copy of current page…', self.save_page_copy)
        self.save_copy_action.setEnabled(False)
        self.register_menu_shortcut(self.save_copy_action, 'Ctrl+S')
        about = bar.addMenu('About')
        self.about_action = about.addAction('About Simple Folder Gallery', lambda: show_about(self))
        for action, sequence in (
            (self.folder_menu, 'Ctrl+E'),
            (self.files_action, 'Ctrl+Shift+F'),
            (self.jump_action, 'Ctrl+F'),
            (self.keybinds_action, 'F9'),
            (self.about_action, 'F1')
        ):
            self.register_menu_shortcut(action, sequence)
        self.slider.valueChanged.connect(self.change_zoom)
        self.gallery.openRequested.connect(self.open_folder)
        self.gallery.step.connect(self.navigate_page)
        self.gallery.zoomStep.connect(self.step_zoom)
        self.fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self.fullscreen_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self.fullscreen_shortcut.setAutoRepeat(False)
        self.fullscreen_shortcut.activated.connect(self.keyboard_play)
        self.refresh_navigation_shortcuts()
        self.enter_shortcuts = []
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.toggle_fullscreen)
            self.enter_shortcuts.append(shortcut)
        self.escape_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self.escape_shortcut.setAutoRepeat(False)
        self.escape_shortcut.setEnabled(False)
        self.escape_shortcut.activated.connect(self.exit_special_mode)
        self.viewer_layout.activate()
        self.frame_layout.activate()
        self.base_min_height = self.minimumSizeHint().height()
        self.setMinimumHeight(self.base_min_height)
        self.update_resize_limits()
        self.update_bottom_items()
        self.title_bar.update_header_items()
        saved_geometry = self.settings.value("window/geometry")
        if saved_geometry is not None:
            self.restoreGeometry(saved_geometry)
        if launch_image:
            QTimer.singleShot(0, lambda: self.open_launch_path(launch_image))
        elif reload.isChecked() and self.last_folder:
            QTimer.singleShot(0, lambda: self.load_folder(self.last_folder, startup=True, add_recent=self.last_add_recent))

    def keyboard_play(self):
        self.toggle_animation()

    def refresh_navigation_shortcuts(self):
        for action, key in zip(self.page_actions, ('backward', 'forward')):
            value = self.bindings[key]
            action.setShortcut(QKeySequence(int(value[4:])) if value else QKeySequence())
        value = self.bindings['keyboard_play']
        self.fullscreen_shortcut.setKey(QKeySequence(int(value[4:])) if value else QKeySequence())
        self.fullscreen_action.setText('Toggle fullscreen\tEnter')

    def update_bottom_items(self):
        if not hasattr(self, 'bottom_items'):
            return
        available = max(0, self.width() - 18)
        visible = list(self.bottom_items)
        def required():
            return sum(w.sizeHint().width() for w in visible) + max(0, len(visible) - 1) * self.bottom_layout.spacing()
        while visible and required() > available:
            visible.pop(0)
        for widget in self.bottom_items:
            widget.setVisible(widget in visible)

    def update_image_actions(self):
        if self.fixed_mode:
            return
        enabled = not self.gallery.pix.isNull()
        for action in (self.fullscreen_action, self.fixed_action, self.reset_zoom_action, self.zoom_in_action, self.zoom_out_action, self.copy_clipboard_action):
            action.setEnabled(enabled)
        for action in self.page_actions:
            action.setEnabled(bool(self.pages))
        for shortcut in (self.fullscreen_shortcut, *self.enter_shortcuts):
            shortcut.setEnabled(enabled or self.isFullScreen() or self.video is not None)

    def update_resize_limits(self):
        if not hasattr(self, 'base_min_height'):
            return
        if self.fixed_mode:
            return
        self.update_image_actions()
        if self.gallery.fullscreen:
            self.setMinimumWidth(0)
            return
        # At the minimum window height the image viewport has its original
        # 100-pixel minimum height. Fit zoom is independent of current zoom.
        width = self.gallery.minimumWidth()
        pix = self.gallery.pix
        if not pix.isNull():
            width = max(width, math.ceil(self.gallery.minimumHeight() * pix.width() / pix.height()))
        width += 18  # normal frame and viewer margins
        screen = self.screen()
        if screen:
            width = min(width, screen.availableGeometry().width())
        self.setMinimumWidth(max(self.title_bar.controls_width() + 2, width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.fixed_mode:
            self.update_bottom_items()

    def clear_status(self):
        self.status.clear()
        self.current_count.clear()
        self.overall_count.clear()
        self.update_bottom_items()

    def exit_special_mode(self):
        if self.fixed_mode:
            self.toggle_fixed()
        elif self.isFullScreen():
            self.toggle_fullscreen()

    def maximize_fixed_image(self):
        if not self.fixed_mode:
            return
        available = self.screen().geometry()
        h = max(self.base_min_height, min(available.height(), int(available.width() / self.fixed_ratio)))
        w = max(1, round(h * self.fixed_ratio))
        self.setGeometry(available.x() + (available.width() - w) // 2,
                         available.y() + (available.height() - h) // 2, w, h)
        self.gallery.update()

    def set_fixed_transparency(self, enabled):
        self.settings.setValue('fixed_transparency', enabled)
        self.gallery.fixed_transparency = enabled
        self.gallery.update()

    def toggle_fixed(self):
        if self.fixed_mode:
            self.fixed_mode = False
            self.gallery.fixed = False
            self.gallery.set_fixed_outline(False)
            self.viewer_root.setAutoFillBackground(True)
            self.update_fixed_stacking(False)
            if sys.platform == 'win32':
                self.enable_native_resize()
            self.gallery.drag = None
            self.gallery.fixed_resize = None
            self.gallery.unsetCursor()
            self.setMinimumSize(0, 0)
            self.gallery.setMinimumSize(100, 100)
            self.gallery.offset = self.fixed_offset
            self.setAcceptDrops(True)
            for action, enabled in self.fixed_actions:
                action.setEnabled(enabled)
            for shortcut, enabled in self.fixed_shortcuts:
                shortcut.setEnabled(enabled)
            self.setMinimumHeight(self.base_min_height)
            self.viewer_layout.setContentsMargins(*((0, 0, 0, 0) if self.fixed_was_fullscreen else (8, 8, 8, 8)))
            for widget in (self.title_bar, self.separator, self.bottom_bar):
                widget.setVisible(not self.fixed_was_fullscreen)
            self.update_resize_limits()
            if self.fixed_was_fullscreen:
                self.showFullScreen()
            elif self.fixed_was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
                self.setGeometry(self.fixed_geometry)
            self.sync_frame()
            self.update_image_actions()
            self.update_bottom_items()
            self.sync_playback_bar()
            self.gallery.clamp()
            self.gallery.setFocus()
            self.gallery.update()
            return
        if self.gallery.pix.isNull():
            return
        self.fixed_geometry = self.geometry()
        self.fixed_was_fullscreen = self.isFullScreen()
        self.fixed_was_maximized = self.isMaximized()
        self.fixed_offset = QPointF(self.gallery.offset)
        self.fixed_ratio = self.gallery.pix.width() / self.gallery.pix.height()
        self.fixed_actions = [(a, a.isEnabled()) for a in self.actions() if a is not self.fixed_action]
        self.fixed_shortcuts = [(a, a.isEnabled()) for a in [
            self.fullscreen_shortcut,
            *self.enter_shortcuts,
            self.escape_shortcut
        ]]
        for a, _ in self.fixed_actions:
            a.setEnabled(False)
        for a, _ in self.fixed_shortcuts:
            a.setEnabled(False)
        self.escape_shortcut.setEnabled(True)
        self.fixed_mode = True
        self.sync_playback_bar()
        self.gallery.fixed = True
        self.gallery.set_fixed_outline(bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier))
        self.viewer_root.setAutoFillBackground(False)
        self.gallery.offset = QPointF()
        self.gallery.drag = None
        self.gallery.held.clear()
        self.gallery.unsetCursor()
        self.setAcceptDrops(False)
        for widget in (self.title_bar, self.separator, self.bottom_bar):
            widget.hide()
        self.viewer_layout.setContentsMargins(0, 0, 0, 0)
        self.gallery.setMinimumSize(1, 1)
        self.showNormal()
        self.sync_frame()
        if sys.platform == 'win32':
            self.enable_native_resize()
        self.update_fixed_stacking(self.isActiveWindow())
        self.setMinimumSize(max(1, round(self.base_min_height * self.fixed_ratio)), self.base_min_height)
        self.maximize_fixed_image()
        self.gallery.setFocus()
        self.gallery.update()

    def toggle_fullscreen(self):
        if self.fixed_mode:
            return
        if not self.isFullScreen():
            if self.gallery.pix.isNull():
                return
            self.was_maximized = self.isMaximized()
            self.previous_geometry = self.normalGeometry() if self.was_maximized else self.geometry()
            self.gallery.fullscreen = True
            self.escape_shortcut.setEnabled(True)
            self.title_bar.hide()
            self.separator.hide()
            self.bottom_bar.hide()
            self.viewer_layout.setContentsMargins(0, 0, 0, 0)
            self.update_resize_limits()
            self.showFullScreen()
        else:
            self.gallery.fullscreen = False
            self.escape_shortcut.setEnabled(False)
            self.viewer_layout.setContentsMargins(8, 8, 8, 8)
            self.title_bar.show()
            self.separator.show()
            self.bottom_bar.show()
            self.update_resize_limits()
            if self.was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
                self.setGeometry(self.previous_geometry)
        self.sync_playback_bar()
        self.update_image_actions()
        if sys.platform == 'win32' and not self.isFullScreen():
            self.enable_native_resize()
        self.sync_frame()
        self.gallery.setFocus()
        self.gallery.invalidate()

    def sync_frame(self):
        inset = 0 if self.fixed_mode or self.isMaximized() or self.isFullScreen() else 1
        self.frame_layout.setContentsMargins(inset, inset, inset, inset)
        color = 'transparent' if self.fixed_mode else ('#626262' if self.isActiveWindow() else '#3c3c3c')
        self.frame.setStyleSheet('QWidget#windowFrame { background-color: ' + color + '; }')

    def changeEvent(self, event):
        super().changeEvent(event)
        if self.fixed_mode and event.type() == QEvent.Type.ActivationChange:
            self.update_fixed_stacking(self.isActiveWindow())
            self.gallery.set_fixed_outline(self.isActiveWindow() and bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier))
        if hasattr(self, 'title_bar'):
            self.title_bar.sync_state()
            self.sync_frame()

    def closeEvent(self, event):
        self.closing = True
        self.memory_timer.stop()
        for job in self.pending.values():
            job.cancelled.set()
        self.stop_animation()
        self.cancel_scan()
        # Save the ordinary window, not the temporary image-only geometry.
        if self.fixed_mode:
            self.toggle_fixed()
        if self.isFullScreen():
            self.toggle_fullscreen()
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.settings.setValue('window/geometry', self.saveGeometry())
        self.settings.sync()
        super().closeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == 'win32':
            self.enable_native_resize()

    def nativeEvent(self, event_type, message):
        return PlatformMixin.nativeEvent(self, event_type, message)

    def fit(self):
        if self.fixed_mode:
            return
        self.slider.setValue(100)
        self.gallery.offset = QPointF()
        self.gallery.update()

    def register_menu_shortcut(self, action, sequence):
        action.setShortcut(QKeySequence(sequence))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.setAutoRepeat(False)
        self.addAction(action)

    @Slot(object, object)
    def animation_ready(self, durations, starts):
        return PlaybackMixin.animation_ready(self, durations, starts)

    @Slot(str)
    def animation_failed(self, message):
        return PlaybackMixin.animation_failed(self, message)

    @Slot(int, int, QImage)
    def animation_frame(self, serial, index, image):
        return PlaybackMixin.animation_frame(self, serial, index, image)

    def step_zoom(self, direction):
        if not self.fixed_mode and not self.gallery.pix.isNull():
            self.slider.setValue(self.slider.value() + direction * 10)

    def change_zoom(self, v):
        self.size.setText(f'{v}%')
        self.gallery.set_zoom(v)

    def navigate_page(self, direction):
        if self.fixed_mode or not self.pages:
            return
        target = self.index + direction
        if not 0 <= target < len(self.pages):
            boundary_beep()
            return
        self.show_page(target)

    def show_page(self, i):
        if self.fixed_mode:
            return
        if not 0 <= i < len(self.pages):
            return
        self.stop_animation()
        self.status.setToolTip('')
        self.fit()
        self.gallery.drag = None
        self.gallery.unsetCursor()
        self.index = i
        self.skipped.clear()
        page_info = self.pages[i]
        path, local, total = page_info.path, page_info.local, page_info.total
        self.status.setText(f'{path.name} - {path.parent.name}' if path.parent.name else path.name)
        self.current_count.setText(f'Page {local}/{total}')
        self.overall_count.setText(f'Overall {i + 1}/{len(self.pages)}')
        self.update_bottom_items()
        if i in self.cache:
            self.gallery.load(path, self.cache[i])
            self.cache.move_to_end(i)
        else:
            self.gallery.pix = QPixmap()
            self.gallery.error = 'Loading…'
            self.gallery.invalidate()
        self.update_resize_limits()
        if is_video(path):
            self.start_video(path)
        self.schedule()
        if animation_candidate(path):
            self.start_animation(path)

    @Slot(int, int, QImage, str, bool)
    def decoded(self, generation, i, image, reason, cancelled):
        return CacheMixin.decoded(self, generation, i, image, reason, cancelled)

    def record_issue(self, path, reason):
        self.issues[str(path)] = reason
        self.issues_action.setText(f'Unreadable files… ({len(self.issues)})')
        self.issues_action.setEnabled(True)

    @Slot(int, object)
    def handle_password_request(self, generation, request):
        return DialogMixin.handle_password_request(self, generation, request)

    def copy_to_clipboard(self):
        if self.fixed_mode or self.gallery.pix.isNull() or not 0 <= self.index < len(self.pages):
            return
        # Copy decoded image pixels, not the file or the scaled viewport.
        # Future animated media can supply its current frame here.
        image = self.gallery.pix.toImage() if self.animation_durations or self.video is not None else self.cache.get(self.index)
        if image is None or image.isNull():
            image = self.gallery.pix.toImage()
        QApplication.clipboard().setImage(image)
        self.gallery.setFocus()

    def save_page_copy(self):
        if not 0 <= self.index < len(self.pages):
            return
        source = self.pages[self.index].path
        destination, _ = QFileDialog.getSaveFileName(
            self,
            'Save copy of current page',
            str(source),
            f'Original file (*{source.suffix});;All files (*)'
        )
        if not destination:
            return
        try:
            if Path(destination).exists() and os.path.samefile(source, destination):
                notice(
                    self,
                    'Save copy of current page',
                    'Choose a different filename or folder from the original.'
                )
                return
            shutil.copyfile(source, destination)
        except OSError as exc:
            notice(self, 'Save copy of current page',f'Could not save the copy: {exc}')
        finally:
            self.gallery.setFocus()

    def dragEnterEvent(self, event):
        if self.dropped_path(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        path = self.dropped_path(event)
        if path:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            if Path(path).is_dir():
                self.load_folder(path, add_recent=False)
            else:
                self.open_image(path)
        else:
            event.ignore()

    @Slot(int, object)
    def folder_scanned(self, generation, result):
        # Ignore results from folders that were closed or replaced during scanning.
        return FolderMixin.folder_scanned(self, generation, result)
