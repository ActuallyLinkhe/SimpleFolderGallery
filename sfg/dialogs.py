"""Dialogs for Simple Folder Gallery."""
import html
import threading
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout, QWidget
from metadata import REPO, ROOT, enrich, load_info
from sfg.settings import BUTTONS, KEY_NAMES, VOLUME_KEYS
from sfg.titlebar import TitleBar


class StyledDialog(QDialog):

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setStyleSheet('StyledDialog { background-color: #626262; }')
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        self.header = TitleBar(self, dialog=True)
        outer.addWidget(self.header)
        line = QWidget()
        line.setFixedHeight(1)
        line.setStyleSheet('background-color: #414141;')
        outer.addWidget(line)
        self.body = QWidget()
        self.body.setAutoFillBackground(True)
        self.body.setStyleSheet('QWidget#dialogBody { background-color: #242424; }')
        self.body.setObjectName('dialogBody')
        outer.addWidget(self.body, 1)


def notice(parent, title, message):
    dialog = StyledDialog(parent, title)
    layout = QVBoxLayout(dialog.body)
    label = QLabel(message)
    label.setWordWrap(True)
    layout.addWidget(label)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    layout.addWidget(buttons)
    buttons.accepted.connect(dialog.accept)
    dialog.exec()


class AboutDialog(StyledDialog):
    updated = Signal(object)

    def __init__(self, parent):
        super().__init__(parent, 'About Simple Folder Gallery')
        self.setFixedWidth(450)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(20, 18, 20, 24)
        layout.setSpacing(8)
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = application_icon()
        if not icon.isNull():
            logo.setPixmap(icon.pixmap(80, 80))
            layout.addWidget(logo)
            layout.addSpacing(20)
        def label(text, size=14):
            item = QLabel(text)
            item.setAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setWordWrap(True)
            item.setStyleSheet(f'font-size: {size}px;')
            item.setOpenExternalLinks(True)
            layout.addWidget(item)
            return item
        label('Simple Folder Gallery', 27)
        label('By ActuallyLinkhe')
        label(f'<a style="color:#b9afe7" href="https://github.com/{REPO}">github.com/{REPO}</a>')
        layout.addSpacing(5)
        self.version_label = label('')
        label('Contributors:')
        self.people = label('')
        notices = QPushButton('Third-party icon license')
        notices.clicked.connect(self.show_icon_license)
        layout.addWidget(notices)
        self.updated.connect(self.render)
        info = load_info()
        self.render(info)
        if info['version'] == 'source' and info['commit'] != 'unknown':
            def worker():
                result = enrich(info)
                try:
                    self.updated.emit(result)
                except RuntimeError:
                    pass
            threading.Thread(target=worker, daemon=True).start()

    def show_icon_license(self):
        path = ROOT / 'assets' / 'icons' / 'LICENSE'
        try:
            notice = path.read_text(encoding='utf-8')
        except OSError:
            notice = 'Icon license file unavailable.'
        dialog = StyledDialog(self, 'Lucide icon license')
        layout = QVBoxLayout(dialog.body)
        label = QLabel(notice)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        layout.addWidget(buttons)
        buttons.accepted.connect(dialog.accept)
        dialog.resize(560, dialog.sizeHint().height())
        dialog.exec()

    def render(self, info):
        commit = info['commit'][:7]
        if info['version'] == 'source' and info.get('modified', False):
            commit += '-modified'
        self.version_label.setText('version: ' + html.escape(info['version']) + ' (' + html.escape(commit) + ')')
        names = []
        for person in info['contributors']:
            name = html.escape(person['name']).replace(' ', '&nbsp;')
            url = html.escape(person['url'], quote=True)
            names.append(f'<a style="color:#b9afe7" href="{url}">{name}</a>' if url else name)
        self.people.setText('<div style="line-height:160%">' + ' &nbsp; '.join(names) + '</div>' if names else 'Unavailable')
        self.adjustSize()


def application_icon():
    for name in ('logo.ico', 'logo.png'):
        path = ROOT / 'assets' / name
        if path.is_file():
            return QIcon(str(path))
    return QIcon()


def show_about(parent):
    dialog = AboutDialog(parent)
    dialog.exec()


class BindCapture(StyledDialog):

    def __init__(self, parent):
        super().__init__(parent, 'Set keybind')
        self.value = None
        layout = QVBoxLayout(self.body)
        layout.addWidget(QLabel('Press a key or mouse button.\nEsc cancels; Delete clears the binding.'))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def keyPressEvent(self, e):
        if e.isAutoRepeat():
            return
        if e.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        if e.key() in VOLUME_KEYS or e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F11, Qt.Key.Key_F5):
            return  # Reserved application shortcuts.
        if e.key() == Qt.Key.Key_Delete:
            self.value = ''
        else:
            self.value = KEY_NAMES.get(e.key(),f'Key:{e.key()}')
        self.accept()

    def mousePressEvent(self, e):
        for name, button in BUTTONS.items():
            if e.button() == button:
                self.value = name
                self.accept()
                return
        e.accept()

