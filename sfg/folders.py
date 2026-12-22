"""Folders for Simple Folder Gallery."""
import os
import sys
import threading
from PySide6.QtCore import QPointF
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog
from pathlib import Path
from sfg import media
from sfg.dialogs import notice
from sfg.scanner import scan_folder
from sfg.viewer import EMPTY_TEXT


class FolderMixin:
    """Main-window operations for scanner; state is owned by Window."""

    def cancel_scan(self):
        # Cancellation is cooperative; the worker checks this event while scanning.
        if self.scan_cancel is not None:
            self.scan_cancel.set()
            self.scan_cancel = None

    def close_folder(self):
        self.stop_animation()
        self.cancel_scan()
        for job in self.pending.values():
            job.cancelled.set()
        self.generation += 1
        self.pool.invalidate()
        self.parent_path = None
        self.pages = []
        self.folder_entries = []
        self.index = 0
        self.cache.clear()
        self.skipped.clear()
        self.issues.clear()
        self.pdf_passwords.clear()
        self.issues_action.setText('Unreadable files…')
        self.issues_action.setEnabled(False)
        self.gallery.has_pages = False
        self.gallery.has_parent = False
        self.gallery.pix = QPixmap()
        self.gallery.error = EMPTY_TEXT
        self.gallery.offset = QPointF()
        self.gallery.drag = None
        self.gallery.wheel = 0
        self.gallery.mode = None
        self.gallery.unsetCursor()
        self.slider.setValue(100)
        self.gallery.invalidate()
        self.clear_status()
        self.update_resize_limits()
        self.close_action.setEnabled(False)
        self.reload_folder_action.setEnabled(False)
        self.folder_menu.setEnabled(False)
        self.files_action.setEnabled(False)
        self.jump_action.setEnabled(False)
        self.save_copy_action.setEnabled(False)
        self.copy_clipboard_action.setEnabled(False)
        self.explorer_action.setEnabled(False)
        self.gallery.setFocus()

    def open_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Select parent folder')
        if path:
            self.load_folder(path)

    def dropped_path(self, event):
        if self.fixed_mode:
            return None
        mime = event.mimeData()
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if Path(path).is_dir() or media.can_open_media(Path(path)):
                return path
        return None

    def open_launch_path(self, path):
        if Path(path).is_dir():
            self.load_folder(path, add_recent=False)
        else:
            self.open_image(path)

    def open_image(self, path):
        image = Path(os.path.abspath(path))
        if not media.can_open_media(image):
            notice(self, 'Open image', 'The selected file is not a readable image.')
            return
        self.load_folder(str(image.parent), add_recent=False, initial_image=image)

    def load_folder(self, path, startup=False, add_recent=True, initial_image=None,
                    refreshing=False, restore_page=None, restore_index=0):
        if not Path(path).is_dir():
            if not startup:
                notice(self, 'Open parent folder', 'Folder is no longer available.')
            return
        path = os.path.abspath(path)
        if not refreshing:
            self.last_folder = path
            self.last_add_recent = add_recent
            self.settings.setValue('last_folder', path)
            self.settings.setValue('last_add_recent', add_recent)
            if add_recent:
                self.recent = [path] + [p for p in self.recent if os.path.normcase(p) != os.path.normcase(path)]
                self.recent = self.recent[:10]
                self.settings.setValue('recent', self.recent)
            self.settings.sync()
            self.refresh_recent()
        self.close_folder()
        self.parent_path = path
        self.gallery.has_parent = True
        self.close_action.setEnabled(True)
        self.reload_folder_action.setEnabled(True)
        self.gallery.error = 'Scanning…'
        self.gallery.invalidate()
        self.status.setText('Scanning…')
        self.update_bottom_items()
        generation = self.generation
        cancelled = threading.Event()
        self.scan_cancel = cancelled
        formats = media.supported_image_formats()
        def request_password(pdf, key, previous):
            request = dict(path=pdf, key=key, previous=previous, password=None, done=threading.Event())
            self.password_requested.emit(generation, request)
            while not request['done'].wait(0.1):
                if cancelled.is_set():
                    return None
            return request['password'] if not cancelled.is_set() else None
        def worker():
            try:
                result = scan_folder(Path(path), formats, initial_image, cancelled, request_password)
                if refreshing and result is not None and restore_page is not None:
                    pages, entries, _, issues, passwords = result
                    index = next((i for i, page in enumerate(pages)
                                  if page.path == restore_page.path and page.pdf_page == restore_page.pdf_page),
                                 min(restore_index, max(0, len(pages) - 1)))
                    result = pages, entries, index, issues, passwords
            except Exception as exc:
                result = str(exc)
            if not cancelled.is_set():
                try:
                    self.scan_finished.emit(generation, result)
                except RuntimeError:
                    pass
        threading.Thread(target=worker, daemon=True).start()

    def folder_scanned(self, generation, result):
        # Ignore results from folders that were closed or replaced during scanning.
        if generation != self.generation or self.scan_cancel is None or self.scan_cancel.is_set():
            return
        self.scan_cancel = None
        if isinstance(result, str):
            self.gallery.error = 'Unable to scan folder.'
            self.gallery.invalidate()
            self.clear_status()
            notice(self, 'Open parent folder', result)
            return
        if result is None:
            return
        self.pages, self.folder_entries, index, issues, self.pdf_passwords = result
        for path, reason in issues.items():
            self.record_issue(path, reason)
        self.gallery.has_pages = bool(self.pages)
        self.folder_menu.setEnabled(bool(self.pages))
        self.files_action.setEnabled(bool(self.pages))
        self.jump_action.setEnabled(bool(self.pages))
        self.save_copy_action.setEnabled(bool(self.pages))
        self.explorer_action.setEnabled(bool(self.pages) and sys.platform == 'win32')
        self.slider.setValue(100)
        if self.pages:
            self.show_page(index)
            self.gallery.setFocus()
        else:
            self.gallery.pix = QPixmap()
            self.gallery.error = 'No supported images found.'
            self.gallery.invalidate()
            self.clear_status()
            self.update_resize_limits()
        if issues:
            self.show_issues()

    def reopen_last_folder(self):
        if self.last_folder:
            self.load_folder(self.last_folder, add_recent=self.last_add_recent)

    def reload_current_folder(self):
        if self.fixed_mode or self.parent_path is None:
            return
        current = self.pages[self.index] if 0 <= self.index < len(self.pages) else None
        self.load_folder(self.parent_path, refreshing=True, restore_page=current, restore_index=self.index)

    def refresh_recent(self):
        self.reopen_action.setEnabled(bool(self.last_folder))
        for action in self.recent_actions:
            self.removeAction(action)
        self.recent_actions.clear()
        self.recent_menu.clear()
        for index, path in enumerate(self.recent):
            action = self.recent_menu.addAction(
                path.replace('&', '&&'),
                lambda checked=False,
                p=path: self.load_folder(p)
            )
            self.register_menu_shortcut(action, f'Ctrl+{(index + 1) % 10}')
            self.recent_actions.append(action)
        if self.recent:
            self.recent_menu.addSeparator()
        clear_action = self.recent_menu.addAction('Clear recent folders', self.clear_recent)
        clear_action.setEnabled(bool(self.recent))
        self.recent_menu.setEnabled(True)

    def clear_recent(self):
        self.recent = []
        self.last_folder = ''
        self.last_add_recent = True
        self.settings.setValue('last_folder', '')
        self.settings.setValue('last_add_recent', True)
        self.settings.setValue('recent', self.recent)
        self.settings.sync()
        self.refresh_recent()

