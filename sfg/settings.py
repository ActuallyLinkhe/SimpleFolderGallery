"""Settings for Simple Folder Gallery."""
import re
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence


MODIFIERS = {
    'Ctrl': Qt.KeyboardModifier.ControlModifier,
    'Shift': Qt.KeyboardModifier.ShiftModifier,
    'Alt': Qt.KeyboardModifier.AltModifier,
    'Meta': Qt.KeyboardModifier.MetaModifier
}


BUTTONS = {
    'Middle mouse button': Qt.MouseButton.MiddleButton,
    'Mouse 4': Qt.MouseButton.BackButton,
    'Mouse 5': Qt.MouseButton.ForwardButton
}


KEY_NAMES = {
    int(Qt.Key.Key_Control): 'Ctrl',
    int(Qt.Key.Key_Shift): 'Shift',
    int(Qt.Key.Key_Alt): 'Alt',
    int(Qt.Key.Key_Meta): 'Meta'
}


DEFAULTS = {'zoom': 'Ctrl', 'pan': 'Middle mouse button', 'vertical': 'Shift', 'horizontal': 'Alt', 'play': 'Key:75', 'prev_frame': 'Key:74', 'next_frame': 'Key:76', 'mute': 'Key:77'}


def binding_name(value):
    if not value:
        return 'Unbound'
    if value.startswith('Key:'):
        key = int(value[4:])
        return KEY_NAMES.get(key, QKeySequence(key).toString() or str(key))
    return value


VOLUME_KEYS = {Qt.Key.Key_Up: 5, Qt.Key.Key_Down: -5, Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}


class SettingsMixin:
    """Load persisted preferences without changing the existing settings keys."""

    def init_settings(self):
        self.settings = QSettings('FolderGallery', 'FolderGallery')
        self.recent = self.settings.value('recent', [], type=list)[:10]
        self.last_folder = self.settings.value('last_folder', self.recent[0] if self.recent else '', type=str)
        self.last_add_recent = self.settings.value('last_add_recent', True, type=bool)
        self.bindings = {k: self.settings.value('keys/' + k, v, type=str) for k, v in DEFAULTS.items()}
        for k, v in DEFAULTS.items():
            value = self.bindings[k]
            if value in {f'Key:{int(key)}' for key in (
                Qt.Key.Key_Space,
                Qt.Key.Key_Return,
                Qt.Key.Key_Enter,
                Qt.Key.Key_F11, Qt.Key.Key_F5, *VOLUME_KEYS
            )}:
                self.bindings[k] = v
                continue
            if value and value not in BUTTONS and value not in MODIFIERS and not re.fullmatch(r'Key:\d+', value):
                self.bindings[k] = v
