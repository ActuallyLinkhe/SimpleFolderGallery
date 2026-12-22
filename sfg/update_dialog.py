"""Startup update notification, with network work outside the GUI thread."""
import sys
from threading import Thread
from PySide6.QtCore import QObject, Signal, Slot, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox
from metadata import load_info
from sfg.updates import check_release, release_url, version_tuple


class UpdateChecker(QObject):
    result = Signal(str, str)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.started = False
        self.result.connect(self.notify, Qt.ConnectionType.QueuedConnection)

    def start(self):
        if self.started:
            return
        self.started = True
        if not getattr(sys, 'frozen', False) or not self.enabled():
            return
        current = load_info().get('version', 'source')
        if version_tuple(current) is None:
            return
        dismissed = self.window.settings.value('updates/dismissed', '', type=str)
        Thread(target=self.fetch, args=(current, dismissed), daemon=True).start()

    def enabled(self):
        return self.window.settings.value('updates/enabled', True, type=bool)

    def fetch(self, current, dismissed):
        tag = check_release(current, dismissed)
        if tag:
            try:
                self.result.emit(current, tag)
            except RuntimeError:
                pass  # Window already destroyed.

    @Slot(str, str)
    def notify(self, current, tag):
        window = self.window
        if window.closing or not self.enabled() or window.settings.value('updates/dismissed', '', type=str) == tag:
            return
        box = QMessageBox(window)
        box.setWindowTitle('Simple Folder Gallery')
        box.setIcon(QMessageBox.Icon.Information)
        box.setText('A new version is available!')
        box.setInformativeText(f'Current version: {current}\nLatest version: {tag}')
        dismiss = box.addButton('Dismiss', QMessageBox.ButtonRole.RejectRole)
        open_page = box.addButton('Open release page', QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(dismiss)
        box.setEscapeButton(dismiss)
        box.exec()
        if window.closing:
            return
        window.settings.setValue('updates/dismissed', tag)
        window.settings.sync()
        if box.clickedButton() == open_page:
            QDesktopServices.openUrl(QUrl(release_url(tag)))
