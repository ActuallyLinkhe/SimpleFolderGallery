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
    'Mouse 4': Qt.MouseButton.BackButton,
    'Mouse 5': Qt.MouseButton.ForwardButton
}


KEY_NAMES = {
    int(Qt.Key.Key_Control): 'Ctrl',
    int(Qt.Key.Key_Shift): 'Shift',
    int(Qt.Key.Key_Alt): 'Alt',
    int(Qt.Key.Key_Meta): 'Meta'
}


DEFAULTS = {'zoom': 'Ctrl', 'vertical': 'Shift', 'horizontal': 'Alt', 'play': 'Key:75', 'prev_frame': 'Key:74', 'next_frame': 'Key:76', 'mute': 'Key:77'}


DEFAULTS.update(mouse_forward='Mouse 5', mouse_backward='Mouse 4',
                forward=f'Key:{int(Qt.Key.Key_Right)}', backward=f'Key:{int(Qt.Key.Key_Left)}',
                volume_up=f'Key:{int(Qt.Key.Key_Up)}', volume_down=f'Key:{int(Qt.Key.Key_Down)}',
                keyboard_play=f'Key:{int(Qt.Key.Key_Space)}')
RESERVED = {int(k) for k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape,
                            Qt.Key.Key_F1, Qt.Key.Key_F5, Qt.Key.Key_F9, Qt.Key.Key_F11)}
MOUSE_NAV = ('mouse_forward', 'mouse_backward')
KEYBOARD = ('forward', 'backward', 'volume_up', 'volume_down', 'keyboard_play',
            'play', 'prev_frame', 'next_frame', 'mute')


def valid_binding(k, value):
    if not value:
        return True
    if k in MOUSE_NAV:
        return value in BUTTONS
    if value in BUTTONS or value in MODIFIERS:
        return k not in KEYBOARD
    return bool(re.fullmatch(r'Key:\d+', value)) and int(value[4:]) not in RESERVED


def binding_name(value):
    if not value:
        return 'Unbound'
    if value.startswith('Key:'):
        key = int(value[4:])
        return KEY_NAMES.get(key, QKeySequence(key).toString() or str(key))
    return value


VOLUME_KEYS = {Qt.Key.Key_Up: 5, Qt.Key.Key_Down: -5}
PAGE_KEYS = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}


class SettingsMixin:
    """Load persisted preferences without changing the existing settings keys."""

    def init_settings(self):
        self.settings = QSettings('FolderGallery', 'FolderGallery')
        self.recent = self.settings.value('recent', [], type=list)[:10]
        self.last_folder = self.settings.value('last_folder', self.recent[0] if self.recent else '', type=str)
        self.last_add_recent = self.settings.value('last_add_recent', True, type=bool)
        self.bindings = {k: self.settings.value('keys/' + k, v, type=str) for k, v in DEFAULTS.items()}
        self.mouse_click_navigation = self.settings.value('keys/mouse_click_navigation', True, type=bool)
        used = set()
        # Existing bindings take priority over newly introduced defaults.
        for k, v in DEFAULTS.items():
            value = self.bindings[k]
            if not valid_binding(k, value):
                value = v
            if value and value in used:
                value = v if v not in used else ''
            self.bindings[k] = value
            if value:
                used.add(value)
