"""Titlebar for Simple Folder Gallery."""
from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QSizePolicy, QToolButton, QWidget


class CaptionButton(QToolButton):
    """Draw simple caption glyphs at the center of a standard Qt button."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setAutoRaise(True)
        self.setFixedSize(32, 26)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event):
        p = QPainter(self)
        highlighted = self.underMouse() or self.isDown()
        if highlighted:
            if self.kind == 'close':
                p.fillRect(self.rect(), QColor('#b50d1d' if self.isDown() else '#e81123'))
            else:
                p.fillRect(self.rect(), self.palette().color(QPalette.ColorRole.Highlight))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        color = QColor('#ffffff') if highlighted and self.kind == 'close' else self.palette().color(QPalette.ColorRole.ButtonText)
        pen = QPen(color)
        pen.setWidthF(1.0)
        p.setPen(pen)
        x, y = self.width() // 2, self.height() // 2
        if self.kind == 'minimize':
            p.drawLine(x - 4, y, x + 4, y)
        elif self.kind == 'maximize':
            p.drawRect(x - 4, y - 4, 8, 8)
        elif self.kind == 'restore':
            p.drawLine(x - 2, y - 4, x - 2, y - 6)
            p.drawLine(x - 2, y - 6, x + 5, y - 6)
            p.drawLine(x + 5, y - 6, x + 5, y + 1)
            p.drawLine(x + 5, y + 1, x + 3, y + 1)
            p.drawRect(x - 5, y - 3, 8, 8)
        else:
            p.drawLine(x - 4, y - 4, x + 4, y + 4)
            p.drawLine(x - 4, y + 4, x + 4, y - 4)
        p.end()


class HeaderText(QPushButton):
    """One text renderer for the caption and all menu triggers."""

    def __init__(self, text, parent, caption=False):
        super().__init__(text, parent)
        self.caption = caption
        self.popup = None
        self.setFixedHeight(26)
        self.setFixedWidth(self.fontMetrics().horizontalAdvance(text) + (0 if caption else 14))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus if caption else Qt.FocusPolicy.TabFocus)
        if caption:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        else:
            self.clicked.connect(self.open_menu)

    def mousePressEvent(self, event):
        # Open on press, so QMenu receives the drag and release itself.
        # Do not start QPushButton's click tracking for this gesture.
        if not self.caption and self.popup is not None and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self.open_menu()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if not self.caption and self.popup is not None and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self.setDown(False)
            self.update()
            return
        super().mouseReleaseEvent(event)

    def open_menu(self):
        if self.popup is not None and not self.popup.isVisible():
            self.popup.popup(self.mapToGlobal(QPoint(0, self.height())))
            self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        palette = self.palette()
        active = not self.caption and (self.underMouse() or self.isDown() or
                  (self.popup is not None and self.popup.isVisible()))
        if active:
            p.fillRect(self.rect(), palette.color(QPalette.ColorRole.Highlight))
        p.setFont(self.font())
        p.setPen(palette.color(QPalette.ColorRole.HighlightedText if active else QPalette.ColorRole.WindowText))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class TitleBar(QWidget):

    def __init__(self, window, dialog=False):
        super().__init__(window)
        self.window = window
        self.dialog = dialog
        self.setFixedHeight(26)
        if not dialog:
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 0, 0)
        row.setSpacing(0)
        self.setAutoFillBackground(True)
        self.row = row
        self.title = HeaderText(window.windowTitle(), self, caption=True)
        row.addWidget(self.title)
        row.addSpacing(10)
        self.menu_buttons = []
        self.caption_buttons = []
        self.menu_count = 0
        self.bar = self  # existing menu construction calls addMenu below
        row.addStretch(1)
        window.windowTitleChanged.connect(self.update_title)
        for name, icon, action in (
            ('Minimize', 'minimize', window.showMinimized),
            ('Maximize / Restore', 'maximize', self.toggle_maximized),
            ('Close', 'close', window.close),
        ):
            if dialog and icon != 'close':
                continue
            button = CaptionButton(icon, self)
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.clicked.connect(action)
            row.addWidget(button)
            self.caption_buttons.append(button)
            if name.startswith('Maximize'):
                self.max_button = button

    def update_title(self, text):
        self.title.setText(text)
        self.title.setFixedWidth(self.title.fontMetrics().horizontalAdvance(text))
        self.title.update()
        self.update_header_items()

    def controls_width(self):
        return sum(button.width() for button in self.caption_buttons)

    def update_header_items(self):
        if self.dialog:
            return
        available = self.width() - self.controls_width()
        show_title = available >= self.title.width() + 18
        show_menus = show_title and available >= self.title.width() + 18 + sum(b.width() for b in self.menu_buttons)
        self.title.setVisible(show_title)
        for button in self.menu_buttons:
            button.setVisible(show_menus)
        self.row.itemAt(1).spacerItem().changeSize(10 if show_title else 0, 0)
        self.row.setContentsMargins(8 if show_title else 0, 0, 0, 0)
        self.row.invalidate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_header_items()

    def minimumSizeHint(self):
        if self.dialog:
            return super().minimumSizeHint()
        hint = super().minimumSizeHint()
        hint.setWidth(self.controls_width())
        return hint

    def addMenu(self, text):
        button = HeaderText(text, self)
        menu = QMenu(text, button)
        button.popup = menu
        menu.aboutToShow.connect(button.update)
        menu.aboutToHide.connect(lambda: QTimer.singleShot(0, button.update))
        self.row.insertWidget(2 + self.menu_count, button)
        self.menu_count += 1
        self.menu_buttons.append(button)
        return menu

    def toggle_maximized(self):
        if self.window.isMaximized():
            self.window.showNormal()
        else:
            self.window.showMaximized()

    def sync_state(self):
        if self.dialog:
            return
        self.max_button.kind = 'restore' if self.window.isMaximized() else 'maximize'
        self.max_button.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window.windowHandle()
            if handle:
                handle.startSystemMove()
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if not self.dialog:
                self.toggle_maximized()
            event.accept()

