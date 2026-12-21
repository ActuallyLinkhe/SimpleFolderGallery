"""Viewer for Simple Folder Gallery."""
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QWidget
from sfg.settings import BUTTONS, DEFAULTS, KEY_NAMES, MODIFIERS


EMPTY_TEXT = 'Choose the parent folder to start reading.\nDouble click to open a parent folder.'


class Gallery(QWidget):
    step = Signal(int)
    zoomStep = Signal(int)
    openRequested = Signal()
    videoClicked = Signal()

    def __init__(self):
        super().__init__()
        self.pix = QPixmap()
        self.zoom = 100
        self.offset = QPointF()
        self.drag = None
        self.wheel = 0
        self.mode = None
        self.error = EMPTY_TEXT
        self.fixed_resize = None
        self.fixed = False
        self.fixed_transparency = True
        self.fixed_outline = False
        self.fullscreen = False
        self.has_pages = False
        self.has_parent = False
        self.bindings = DEFAULTS.copy()
        self.mouse_click_navigation = True
        self.held = set()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(100, 100)

    def load(self, path, image):
        self.pix = QPixmap.fromImage(image)
        self.error = 'Unable to load: ' + path.name
        self.offset = QPointF()
        self.invalidate()

    def invalidate(self):
        self.update()

    def dimensions(self):
        if self.pix.isNull():
            return 0, 0
        w, h = self.pix.width(), self.pix.height()
        scale = min(self.width() / w, self.height() / h) * (100 if self.fixed else self.zoom) / 100
        return w * scale, h * scale

    def clamp(self):
        w, h = self.dimensions()
        x = max(0, (w - self.width()) / 2)
        y = max(0, (h - self.height()) / 2)
        self.offset = QPointF(max(-x, min(x, self.offset.x())), max(-y, min(y, self.offset.y())))

    def set_zoom(self, v):
        self.offset = self.offset * (v / self.zoom)
        self.zoom = v
        self.clamp()
        self.invalidate()

    def paintEvent(self, e):
        p = QPainter(self)
        if self.fixed and self.fixed_transparency:
            # Replace old frame pixels, including transparent animation areas.
            # Alpha 1 keeps Windows layered-window mouse hit testing available.
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillRect(self.rect(), QColor(0, 0, 0, 1))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        else:
            p.fillRect(self.rect(), QColor('#000000' if self.fullscreen and not self.fixed else '#171717'))
        if self.pix.isNull():
            if self.fullscreen:
                return
            p.setPen(QColor('#aaa'))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.error)
            return
        w, h = self.dimensions()
        self.clamp()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # Render directly from the original-resolution pixmap at every zoom level.
        p.drawPixmap(
            QRectF(
                (self.width() - w) / 2 + self.offset.x(),
                (self.height() - h) / 2 + self.offset.y(),
                w,
                h
            ),
            self.pix,
            QRectF(self.pix.rect())
        )

        if self.fixed and self.fixed_outline:
            # Draw inside the viewport without changing its geometry.
            p.setPen(QColor(0, 0, 0))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
            p.setPen(QColor(255, 255, 255))
            p.drawRect(self.rect().adjusted(1, 1, -2, -2))

    def set_fixed_outline(self, visible):
        visible = bool(visible and self.fixed)
        if self.fixed_outline != visible:
            self.fixed_outline = visible
            self.update()

    def resizeEvent(self, e):
        self.clamp()
        self.invalidate()

    def wheelEvent(self, e):
        if self.fixed:
            e.accept()
            return
        mods = e.modifiers()
        mode = next((k for k in ('zoom', 'vertical', 'horizontal') if self.active(self.bindings[k], mods, e.buttons())), 'page')
        if mode != self.mode:
            self.wheel = 0
            self.mode = mode
        delta = e.angleDelta().y() or e.angleDelta().x()
        if mode in ('vertical', 'horizontal'):
            amount = delta / 120 * 80
            self.offset += QPointF(amount if mode == 'horizontal' else 0, amount if mode == 'vertical' else 0)
            self.clamp()
            self.update()
        elif delta:
            self.wheel += delta
            while abs(self.wheel) >= 120:
                direction = 1 if self.wheel > 0 else -1
                self.wheel -= direction * 120
                if mode == 'zoom':
                    self.zoomStep.emit(direction)
                else:
                    self.step.emit(-direction)
        e.accept()

    def active(self, value, mods, buttons):
        if value in MODIFIERS:
            return bool(mods & MODIFIERS[value])
        if value in BUTTONS:
            return bool(buttons & BUTTONS[value])
        return bool(value and value in self.held)

    def keyPressEvent(self, e):
        if self.fixed:
            if e.key() == Qt.Key.Key_Control:
                self.set_fixed_outline(True)
            e.accept()
            return
        self.held.add(KEY_NAMES.get(e.key(),f'Key:{e.key()}'))
        e.accept()

    def keyReleaseEvent(self, e):
        if self.fixed:
            if e.key() == Qt.Key.Key_Control and not e.isAutoRepeat():
                self.set_fixed_outline(False)
            e.accept()
            return
        if not e.isAutoRepeat():
            self.held.discard(KEY_NAMES.get(e.key(),f'Key:{e.key()}'))
        e.accept()

    def focusOutEvent(self, e):
        self.set_fixed_outline(False)
        self.held.clear()
        self.drag = None
        self.fixed_resize = None
        self.unsetCursor()
        super().focusOutEvent(e)

    def fixed_edges(self, pos):
        x, y = pos.x(), pos.y()
        return (-1 if x < 8 else 1 if x >= self.width() - 8 else 0,
                -1 if y < 8 else 1 if y >= self.height() - 8 else 0)

    def fixed_resize_move(self, point):
        edges, start, rect = self.fixed_resize
        ex, ey = edges
        delta = point - start
        ratio = self.window().fixed_ratio
        dw = ex * delta.x()
        dh = ey * delta.y()
        if ex and ey:
            h = rect.height() + (dw / ratio + dh) / 2
        elif ex:
            h = rect.height() + dw / ratio
        else:
            h = rect.height() + dh
        h = round(max(self.window().base_min_height, min(h, 16777215 / max(1, ratio))))
        w = max(1, round(h * ratio))
        x = rect.x() + (rect.width() - w if ex < 0 else 0 if ex > 0 else (rect.width() - w) // 2)
        y = rect.y() + (rect.height() - h if ey < 0 else 0 if ey > 0 else (rect.height() - h) // 2)
        self.window().setGeometry(x, y, w, h)

    def fixed_cursor(self, edges):
        x, y = edges
        shape = (Qt.CursorShape.SizeFDiagCursor if x == y else Qt.CursorShape.SizeBDiagCursor) if x and y else Qt.CursorShape.SizeHorCursor if x else Qt.CursorShape.SizeVerCursor if y else Qt.CursorShape.ArrowCursor
        self.setCursor(shape)

    def mousePressEvent(self, e):
        if self.fixed:
            if e.button() == Qt.MouseButton.RightButton:
                self.window().toggle_fixed()
                e.accept()
                return
            if e.button() == Qt.MouseButton.LeftButton:
                edges = self.fixed_edges(e.position())
                if any(edges):
                    self.fixed_resize = (
                        edges,
                        e.globalPosition().toPoint(),
                        QRect(self.window().geometry())
                    )
                    self.fixed_cursor(edges)
                    e.accept()
                    return
                self.drag = e.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            e.accept()
            return
        self.setFocus()
        if e.button() == Qt.MouseButton.LeftButton:
            w, h = self.dimensions()
            self.clamp()
            rect = QRectF((self.width() - w) / 2 + self.offset.x(),
                          (self.height() - h) / 2 + self.offset.y(), w, h)
            if getattr(self.window(), 'video', None) is not None and rect.contains(e.position()):
                self.videoClicked.emit()
            elif self.has_pages and self.mouse_click_navigation:
                self.step.emit(1)
            e.accept()
            return
        if e.button() == Qt.MouseButton.RightButton:
            if self.has_pages and self.mouse_click_navigation:
                self.step.emit(-1)
            e.accept()
            return
        for key, direction in (('mouse_forward', 1), ('mouse_backward', -1)):
            if e.button() == BUTTONS.get(self.bindings[key]):
                if self.has_pages:
                    self.step.emit(direction)
                e.accept()
                return
        if (e.buttons() & Qt.MouseButton.MiddleButton):
            self.drag = e.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            e.accept()

    def mouseDoubleClickEvent(self, e):
        if self.fixed:
            if e.button() == Qt.MouseButton.LeftButton:
                self.drag = None
                self.fixed_resize = None
                self.unsetCursor()
                self.window().maximize_fixed_image()
            e.accept()
            return
        if e.button() == Qt.MouseButton.LeftButton and not self.has_parent:
            self.openRequested.emit()
            e.accept()
            return
        self.mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.fixed:
            if self.fixed_resize is not None and e.buttons() & Qt.MouseButton.LeftButton:
                self.fixed_resize_move(e.globalPosition().toPoint())
            elif self.drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
                self.window().move(e.globalPosition().toPoint() - self.drag)
            else:
                self.fixed_cursor(self.fixed_edges(e.position()))
            e.accept()
            return
        if (e.buttons() & Qt.MouseButton.MiddleButton):
            if self.drag is not None:
                self.offset += e.position() - self.drag
                self.clamp()
                self.update()
            self.drag = e.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            self.drag = None
            self.unsetCursor()

    def mouseReleaseEvent(self, e):
        if self.fixed:
            if e.button() == Qt.MouseButton.LeftButton:
                self.drag = None
                self.fixed_resize = None
                self.fixed_cursor(self.fixed_edges(e.position()))
            e.accept()
            return
        if not (e.buttons() & Qt.MouseButton.MiddleButton):
            self.drag = None
            self.unsetCursor()

