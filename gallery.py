import os, re, sys, shutil, math, html, threading, bisect
from contextlib import ExitStack
from metadata import load_info, enrich, ROOT, REPO
from pathlib import Path
from sfg.models import Page
from collections import OrderedDict
import struct
import hashlib
import base64
from PIL import Image, ImageMath
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
from PySide6.QtCore import QUrl, Qt, QEvent, QRect, QTimer, QPointF, QRectF, Signal, QObject, Slot, QSettings, QSize, QPoint
from PySide6.QtGui import QPainter, QColor, QImageReader, QPixmap, QCursor, QImage, QKeySequence, QPalette, QPen, QShortcut, QIcon
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QMainWindow,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QComboBox,
    QSlider,
    QLabel,
    QFileDialog,
    QAbstractScrollArea,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QAbstractItemView,
    QMenu,
    QToolButton,
    QSizePolicy
)


def natural(s):
    return tuple((1, int(x)) if x.isdigit() else (0, x.casefold()) for x in re.split(r'(\d+)', s))


def folder_key(s):
    m = re.match(r'^\[(\d+)(?:-(\d+))?\]', s)
    return (int(m[1]), int(m[2] or - 1), natural(s)) if m else (float('inf'), 0, natural(s))


def page_key(p):
    m = re.search(r'(\d+)$', p.stem)
    return (int(m[1]) if m else float('inf'), natural(p.name))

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
EMPTY_TEXT = 'Choose the parent folder to start reading.\nDouble click to open a parent folder.'

DEFAULTS = {'zoom': 'Ctrl', 'pan': 'Middle mouse button', 'vertical': 'Shift', 'horizontal': 'Alt', 'play': 'Key:75', 'prev_frame': 'Key:74', 'next_frame': 'Key:76', 'mute': 'Key:77'}


def binding_name(value):
    if not value:
        return 'Unbound'
    if value.startswith('Key:'):
        key = int(value[4:])
        return KEY_NAMES.get(key, QKeySequence(key).toString() or str(key))
    return value


def is_pdf(path):
    return path.suffix.lower() == '.pdf'


def is_psd(path):
    return path.suffix.lower() == '.psd'


def load_psd_composite(path):
    # Pillow's PSD decoder uses the RGB band count rather than the stored
    # channel count when locating the RLE data in RGB files with >4 channels.
    with Image.open(path, formats=['PSD']) as source, open(path, 'rb') as stream:
        stream.seek(12)
        channels, height, width, depth, mode = struct.unpack('>HIIHH', stream.read(14))
        if mode != 3 or depth != 8 or channels <= 4:
            return source.convert('RGBA')
        for _ in range(2):
            stream.seek(struct.unpack('>I', stream.read(4))[0], 1)
        section_size = struct.unpack('>I', stream.read(4))[0]
        section_end = stream.tell() + section_size
        has_alpha = False
        if section_size >= 6:
            layer_size = struct.unpack('>I', stream.read(4))[0]
            if layer_size >= 2:
                has_alpha = struct.unpack('>h', stream.read(2))[0] < 0
        stream.seek(section_end)
        compression = struct.unpack('>H', stream.read(2))[0]
        if compression not in (0, 1):
            raise OSError('Unsupported multi-channel PSD compression')
        if compression == 1:
            counts = struct.unpack(f'>{channels * height}H', stream.read(channels * height * 2))
        bands = []
        for index in range(4 if has_alpha else 3):
            length = sum(counts[index * height:(index + 1) * height]) if compression == 1 else width * height
            data = stream.read(length)
            if len(data) != length:
                raise OSError('Truncated PSD composite')
            bands.append(Image.frombytes('L', (width, height), data,
                                         'packbits' if compression == 1 else 'raw', 'L'))
        if not has_alpha:
            return Image.merge('RGB', bands).convert('RGBA')
        alpha = bands[3]
        # PSD merged transparency is stored against white. Recover straight RGB.
        denominator = alpha.point([max(1, value) for value in range(256)])
        rgb = [ImageMath.lambda_eval(
            lambda v: v['convert'](((v['c'] - 255) * 255 + v['a'] * 255 + v['d'] / 2) / v['d'], 'L'),
            c=band, a=alpha, d=denominator) for band in bands[:3]]
        return Image.merge('RGBA', (*rgb, alpha))


def render_psd(path):
    composite = load_psd_composite(path)
    width, height = composite.size
    pixels = composite.tobytes()
    return QImage(pixels, width, height, width * 4,
                  QImage.Format.Format_RGBA8888).copy()


VIDEO_EXTENSIONS = {'.mp4', '.m4v', '.mkv', '.webm', '.mov', '.avi', '.wmv', '.mpeg', '.mpg'}
VOLUME_KEYS = {Qt.Key.Key_Up: 5, Qt.Key.Key_Down: -5, Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}

def is_video(path):
    return path.suffix.lower() in VIDEO_EXTENSIONS


ANIMATION_EXTENSIONS = {'.gif', '.webp', '.png', '.apng'}


def animation_candidate(path):
    return path.suffix.lower() in ANIMATION_EXTENSIONS


class AnimationSession(QObject):
    ready = Signal(object, object)
    frame = Signal(int, int, QImage)
    failed = Signal(str)

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.condition = threading.Condition()
        self.cancelled = False
        self.request = None

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self):
        with self.condition:
            self.cancelled = True
            self.condition.notify_all()

    def seek(self, serial, index):
        with self.condition:
            self.request = (serial, index)
            self.condition.notify_all()

    def run(self):
        try:
            with ExitStack() as stack:
                source = stack.enter_context(Image.open(self.path))
                first = int(bool(source.info.get('default_image', False)))
                count = getattr(source, 'n_frames', 1)
                if count - first < 2:
                    self.ready.emit([], [])
                    return
                durations = []
                for index in range(first, count):
                    if self.cancelled:
                        return
                    source.seek(index)
                    durations.append(max(10, int(source.info.get('duration', 100) or 100)))
                starts = [0]
                for duration in durations:
                    starts.append(starts[-1] + duration)
                if self.cancelled:
                    return
                # Start playback with a fresh decoder, independent of the timing scan.
                stack.close()
                source = stack.enter_context(Image.open(self.path))
                self.ready.emit(durations, starts)
                while True:
                    with self.condition:
                        self.condition.wait_for(lambda: self.cancelled or self.request is not None)
                        if self.cancelled:
                            return
                        serial, index = self.request
                        self.request = None
                    target = index + first
                    # Reopen for backward seeks instead of relying on decoder rewind state.
                    if target < source.tell():
                        stack.close()
                        source = stack.enter_context(Image.open(self.path))
                    source.seek(target)
                    rgba = source.convert('RGBA')
                    w, h = rgba.size
                    image = QImage(rgba.tobytes(), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
                    if not self.cancelled:
                        self.frame.emit(serial, index, image)
        except Exception as exc:
            if not self.cancelled:
                self.failed.emit(str(exc))


def password_key(path):
    # Content identity lets renamed or moved copies reuse the same password.
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return 'pdfPasswords/' + digest.hexdigest()


def protect_password(data, decrypt=False):
    # DPAPI uses the current Windows account; never fall back to plaintext.
    if sys.platform != 'win32':
        raise OSError('Persistent password storage requires Windows DPAPI.')
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel.LocalFree(output.pbData)


def pdf_page_count(path, password=None):
    document = QPdfDocument(None)
    try:
        if password is not None:
            document.setPassword(password)
        error = document.load(str(path))
        return document.pageCount() if error == QPdfDocument.Error.None_ else 0, error
    finally:
        document.close()


class PdfDocumentCache:
    """One document, owned and closed exclusively by its decoding thread."""
    def __init__(self):
        self.document = None
        self.key = None

    def clear(self):
        if self.document is not None:
            self.document.close()
            self.document = None
        self.key = None

    def get(self, path, password, generation):
        stat = path.stat()
        key = (generation, path, password, stat.st_size, stat.st_mtime_ns,
               stat.st_ctime_ns)
        if self.key == key and self.document is not None:
            return self.document
        self.clear()
        document = QPdfDocument(None)
        try:
            if password is not None:
                document.setPassword(password)
            if document.load(str(path)) != QPdfDocument.Error.None_:
                return None
            self.document = document
            self.key = key
            return document
        finally:
            if self.document is not document:
                document.close()


def pdf_render_size(document, page):
    if not 0 <= page < document.pageCount():
        return None
    points = document.pagePointSize(page)
    if min(points.width(), points.height()) <= 0:
        return None
    scale = min(300 / 72, 8192 / max(points.width(), points.height()))
    return QSize(max(1, round(points.width() * scale)),
                 max(1, round(points.height() * scale)))


def render_pdf_page(document, page):
    size = pdf_render_size(document, page)
    if size is None:
        return QImage()
    rendered = document.render(page, size)
    if rendered.isNull():
        return rendered
    image = QImage(rendered.size(), QImage.Format.Format_RGB32)
    if image.isNull():
        return image
    image.fill(QColor('white'))
    painter = QPainter(image)
    painter.drawImage(0, 0, rendered)
    painter.end()
    return image


MIB = 1024 * 1024
MAX_CACHE = 512 * MIB


def memory_budget():
    if sys.platform == 'win32':
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ('total', 'available', 'page_total',
                'page_available', 'virtual_total', 'virtual_available', 'extended')]
        try:
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return min(MAX_CACHE, status.available // 10)
        except (OSError, AttributeError):
            pass
    return 256 * MIB


def decode_estimate(path, pdf_page, document=None):
    # Header-only estimate; unknown sizes are not speculatively decoded.
    if pdf_page is not None:
        size = pdf_render_size(document, pdf_page) if document is not None else None
        return size.width() * size.height() * 12 if size is not None else None
    if is_psd(path) or path.suffix.lower() == '.apng':
        with Image.open(path) as source:
            w, h = source.size
        return w * h * (32 if is_psd(path) else 16)
    size = QImageReader(str(path)).size()
    if size.isValid():
        return size.width() * size.height() * 16
    return None


class DecodeSignals(QObject):
    done = Signal(int, int, QImage, str, bool)


class Decode:

    def __init__(self, generation, index, path, pdf_page=None, password=None, allowance=None):
        self.generation = generation
        self.index = index
        self.path = path
        self.pdf_page = pdf_page
        self.password = password
        self.signals = DecodeSignals()
        self.cancelled = threading.Event()
        self.allowance = allowance

    def run(self, pdf_cache):
        reason = ''
        if self.cancelled.is_set():
            self.signals.done.emit(self.generation, self.index, QImage(), '', True)
            return
        document = None
        if self.pdf_page is not None:
            try:
                document = pdf_cache.get(self.path, self.password, self.generation)
            except Exception as exc:
                reason = str(exc)
        else:
            pdf_cache.clear()
        if self.allowance is not None:
            try:
                estimate = decode_estimate(self.path, self.pdf_page, document)
            except Exception:
                estimate = None
            if (self.cancelled.is_set() or estimate is None or
                    estimate > min(self.allowance, memory_budget())):
                pdf_cache.clear()
                self.signals.done.emit(self.generation, self.index, QImage(), '', True)
                return
        if self.cancelled.is_set():
            self.signals.done.emit(self.generation, self.index, QImage(), '', True)
            return
        try:
            if self.pdf_page is not None:
                image = render_pdf_page(document, self.pdf_page) if document is not None else QImage()
            elif self.path.suffix.lower() == '.apng':
                with Image.open(self.path) as source:
                    rgba = source.convert('RGBA')
                    w, h = rgba.size
                    image = QImage(rgba.tobytes(), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
            elif is_psd(self.path):
                image = render_psd(self.path)
            else:
                reader = QImageReader(str(self.path))
                reader.setAutoTransform(True)
                image = reader.read()
                if image.isNull():
                    reason = reader.errorString()
        except Exception as exc:
            image = QImage()
            reason = str(exc)
        cancelled = self.cancelled.is_set()
        if cancelled or memory_budget() < 128 * MIB:
            pdf_cache.clear()
        self.signals.done.emit(self.generation, self.index, QImage() if cancelled else image,
                               (reason or 'Unable to decode image or PDF page.') if image.isNull() else '', cancelled)


class DecodePool:
    """Two persistent workers with bounded, thread-owned PDF document caches."""
    def __init__(self):
        self.condition = threading.Condition()
        self.jobs = []
        self.epoch = 0
        self.stopping = False
        self.threads = [threading.Thread(target=self.worker, name=f'GalleryDecode-{i}')
                        for i in range(2)]
        self.started = False

    def start(self, job, priority=0):
        with self.condition:
            if self.stopping:
                return
            if not self.started:
                self.started = True
                for thread in self.threads:
                    thread.start()
            self.jobs.append((priority, job))
            self.condition.notify_all()

    def invalidate(self):
        with self.condition:
            self.epoch += 1
            self.condition.notify_all()

    def worker(self):
        cache = PdfDocumentCache()
        epoch = -1
        try:
            while True:
                with self.condition:
                    if not self.jobs and not self.stopping and epoch == self.epoch:
                        self.condition.wait(timeout=10)
                    if self.stopping:
                        break
                    reset = epoch != self.epoch or not self.jobs
                    epoch = self.epoch
                    job = None
                    if self.jobs:
                        index = max(range(len(self.jobs)), key=lambda i: self.jobs[i][0])
                        _, job = self.jobs.pop(index)
                if reset:
                    cache.clear()
                if job is not None:
                    try:
                        job.run(cache)
                    except Exception as exc:
                        cache.clear()
                        job.signals.done.emit(job.generation, job.index, QImage(),
                                              str(exc), job.cancelled.is_set())
        finally:
            cache.clear()

    def shutdown(self):
        with self.condition:
            self.stopping = True
            self.jobs.clear()
            self.condition.notify_all()
        if self.started:
            for thread in self.threads:
                thread.join()


def scan_folder(root, formats, initial_image, cancelled, request_password):
    # Runs off the UI thread; only return plain page data, never Qt widgets.
    groups = []
    issues = {}
    passwords = {}
    def walk_error(exc):
        issues[str(exc.filename or root)] = str(exc)
    for directory, _, names in os.walk(root, onerror=walk_error):
        if cancelled.is_set():
            return None
        files = []
        for name in names:
            if cancelled.is_set():
                return None
            if is_video(Path(name)) or is_pdf(Path(name)) or is_psd(Path(name)) or Path(name).suffix.lower() == '.apng' or Path(name).suffix.lower().lstrip('.') in formats:
                files.append(Path(directory) / name)
        if initial_image is not None and Path(directory) == initial_image.parent and initial_image not in files:
            files.append(initial_image)
        if files:
            groups.append((Path(directory).relative_to(root), sorted(files, key=page_key)))
    if cancelled.is_set():
        return None
    groups.sort(key=lambda g: tuple(folder_key(s) for s in g[0].parts))
    pages = []
    entries = []
    index = 0
    target = os.path.normcase(str(initial_image)) if initial_image is not None else None
    def add_group(name, items):
        nonlocal index
        if not items:
            return
        group = len(entries)
        entries.append((name, len(pages)))
        for local, (path, pdf_page) in enumerate(items, 1):
            if cancelled.is_set():
                return
            if target is not None and os.path.normcase(str(path)) == target and pdf_page in (None, 0):
                index = len(pages)
            pages.append(Page(path, group, local, len(items), pdf_page))

    for folder, files in groups:
        if cancelled.is_set():
            return None
        readable = []
        for f in files:
            if cancelled.is_set():
                return None
            if is_pdf(f):
                continue
            # Defer ordinary media validation until decoding/playback. Opening
            # every file during discovery makes large collections I/O-bound.
            readable.append((f, None))
        add_group(str(folder) if folder.parts else '(Root folder)', readable)
        for f in files:
            if cancelled.is_set():
                return None
            if is_pdf(f):
                try:
                    count, error = pdf_page_count(f)
                    if error == QPdfDocument.Error.IncorrectPassword:
                        key = password_key(f)
                        previous = None
                        while not cancelled.is_set():
                            password = request_password(f, key, previous)
                            if password is None:
                                issues[str(f)] = 'Password-protected PDF skipped.'
                                break
                            count, error = pdf_page_count(f, password)
                            if error == QPdfDocument.Error.None_ and count:
                                passwords[f] = password
                                request_password(f, key, ('validated', password))
                                break
                            if error != QPdfDocument.Error.IncorrectPassword:
                                break
                            previous = 'incorrect'
                    if count:
                        add_group(str(f.relative_to(root)), [(f, n) for n in range(count)])
                    elif str(f) not in issues:
                        issues[str(f)] = 'PDF: ' + error.name if error != QPdfDocument.Error.None_ else 'PDF contains no pages.'
                except Exception as exc:
                    issues[str(f)] = str(exc)
    if cancelled.is_set():
        return None
    return pages, entries, index, issues, passwords


class Gallery(QWidget):
    step = Signal(int)
    zoomStep = Signal(int)
    openRequested = Signal()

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
        self.fullscreen = False
        self.has_pages = False
        self.has_parent = False
        self.bindings = DEFAULTS.copy()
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
        p.fillRect(self.rect(), QColor('#000000' if self.fullscreen or self.fixed else '#171717'))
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
            e.accept()
            return
        self.held.add(KEY_NAMES.get(e.key(),f'Key:{e.key()}'))
        e.accept()

    def keyReleaseEvent(self, e):
        if self.fixed:
            e.accept()
            return
        if not e.isAutoRepeat():
            self.held.discard(KEY_NAMES.get(e.key(),f'Key:{e.key()}'))
        e.accept()

    def focusOutEvent(self, e):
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
            if self.has_pages:
                self.step.emit(1)
            e.accept()
            return
        if e.button() == Qt.MouseButton.RightButton:
            if self.has_pages:
                self.step.emit(-1)
            e.accept()
            return
        if self.active(self.bindings['pan'], e.modifiers(), e.buttons()):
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
        if self.active(self.bindings['pan'], e.modifiers(), e.buttons()):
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
        if not self.active(self.bindings['pan'], e.modifiers(), e.buttons()):
            self.drag = None
            self.unsetCursor()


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
        if e.key() in VOLUME_KEYS or e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F11):
            return  # Reserved for fullscreen.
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


class Window(QMainWindow):
    scan_finished = Signal(int, object)
    password_requested = Signal(int, object)

    def __init__(self, launch_image=None):
        super().__init__()
        self.fixed_mode = False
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
                Qt.Key.Key_F11, *VOLUME_KEYS
            )}:
                self.bindings[k] = v
                continue
            if value and value not in BUTTONS and value not in MODIFIERS and not re.fullmatch(r'Key:\d+', value):
                self.bindings[k] = v
        self.frame = QWidget()
        self.frame.setObjectName("windowFrame")
        self.setCentralWidget(self.frame)
        self.frame_layout = QVBoxLayout(self.frame)
        self.frame_layout.setSpacing(0)
        self.frame_layout.setContentsMargins(1, 1, 1, 1)
        root = QWidget()
        root.setObjectName("galleryRoot")
        root.setAutoFillBackground(True)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(8, 8, 8, 8)
        self.viewer_layout = layout
        self.gallery = Gallery()
        self.gallery.bindings = self.bindings
        layout.addWidget(self.gallery, 1)
        self.video = None
        self.video_sink = None
        self.video_audio = None
        self.volume = max(0, min(100, self.settings.value('video/volume', 100, type=int)))
        self.muted = self.settings.value('video/muted', False, type=bool)
        self.animation = None
        self.animation_durations = []
        self.animation_starts = []
        self.animation_index = 0
        self.animation_serial = 0
        self.animation_waiting = False
        self.animation_playing = False
        self.animation_timer = QTimer(self)
        self.animation_timer.setSingleShot(True)
        self.animation_timer.timeout.connect(self.animation_tick)
        self.playback_bar = QWidget(root)
        playback = QHBoxLayout(self.playback_bar)
        playback.setContentsMargins(0, 0, 0, 0)
        self.play_button = QPushButton()
        self.restart_button = QPushButton()
        self.restart_button.setIcon(self.playback_icon("restart"))
        self.restart_button.setToolTip('Restart')
        self.restart_button.setAccessibleName('Restart')
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.time_label = QLabel('0:00 / 0:00')
        self.loop_button = QPushButton()
        self.loop_button.setToolTip('Loop playback')
        self.loop_button.setAccessibleName('Loop playback')
        self.update_play_button()
        for button in (self.play_button, self.restart_button, self.loop_button):
            button.setIconSize(QSize(18, 18))
            button.setFixedWidth(30)
        # Keep the native Fusion button geometry identical in both loop states.
        button_height = self.play_button.sizeHint().height()
        for button in (self.play_button, self.restart_button, self.loop_button):
            button.setFixedHeight(button_height)
        self.loop_button.setCheckable(True)
        self.loop_button.toggled.connect(self.update_loop_icon)
        self.loop_button.toggled.connect(self.update_video_loop)
        self.loop_button.setChecked(True)
        for widget in (self.play_button, self.restart_button, self.timeline, self.time_label, self.loop_button):
            playback.addWidget(widget)
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mute_button = QPushButton()
        self.mute_button.setFixedSize(30, button_height)
        self.mute_button.setIconSize(QSize(18, 18))
        self.mute_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mute_button.clicked.connect(self.toggle_mute)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setFixedWidth(75)
        self.volume_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.volume_slider.setValue(self.volume)
        self.volume_slider.valueChanged.connect(self.set_volume)
        playback.addWidget(self.mute_button)
        playback.addWidget(self.volume_slider)
        self.update_volume_controls()
        self.volume_shortcuts = []
        for key, delta in VOLUME_KEYS.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(True)
            shortcut.activated.connect(lambda d=delta: self.set_volume(self.volume + d))
            self.volume_shortcuts.append(shortcut)
        self.playback_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.playback_bar)
        self.playback_bar.hide()
        self.play_button.clicked.connect(self.toggle_animation)
        self.restart_button.clicked.connect(self.restart_media)
        self.timeline.valueChanged.connect(self.seek_animation)
        self.timeline.sliderPressed.connect(self.animation_timer.stop)
        self.timeline.sliderReleased.connect(self.resume_animation_timer)
        self.animation_shortcuts = []
        self.refresh_animation_shortcuts()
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
        for action, sequence in (
            (self.open_action, 'Ctrl+O'),
            (self.close_action, 'Ctrl+W'),
            (self.reopen_action, 'Ctrl+Shift+T')
        ):
            action.setShortcut(QKeySequence(sequence))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.setAutoRepeat(False)
            self.addAction(action)
        self.close_action.setEnabled(False)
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
        self.fullscreen_action = view.addAction('Toggle fullscreen\tSpacebar/Enter', self.toggle_fullscreen)
        self.fixed_action = view.addAction('Toggle fixed image', self.toggle_fixed)
        self.register_menu_shortcut(self.fixed_action, 'F11')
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
            (reload, 'F4'),
            (self.keybinds_action, 'F9'),
            (self.about_action, 'F1')
        ):
            self.register_menu_shortcut(action, sequence)
        self.slider.valueChanged.connect(self.change_zoom)
        self.gallery.openRequested.connect(self.open_folder)
        self.gallery.step.connect(self.navigate_page)
        self.gallery.zoomStep.connect(lambda d: self.slider.setValue(self.slider.value() + d * 10))
        self.fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self.fullscreen_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self.fullscreen_shortcut.setAutoRepeat(False)
        self.fullscreen_shortcut.activated.connect(self.toggle_fullscreen)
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
            QTimer.singleShot(0, lambda: self.open_image(launch_image))
        elif reload.isChecked() and self.last_folder:
            QTimer.singleShot(0, lambda: self.load_folder(self.last_folder, startup=True, add_recent=self.last_add_recent))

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
        for action in (self.fullscreen_action, self.fixed_action, self.reset_zoom_action, self.copy_clipboard_action):
            action.setEnabled(enabled)
        for shortcut in (self.fullscreen_shortcut, *self.enter_shortcuts):
            shortcut.setEnabled(enabled or self.isFullScreen())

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

    def toggle_fixed(self):
        if self.fixed_mode:
            self.fixed_mode = False
            self.gallery.fixed = False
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
        color = '#626262' if self.isActiveWindow() else '#3c3c3c'
        self.frame.setStyleSheet('QWidget#windowFrame { background-color: ' + color + '; }')

    def update_fixed_stacking(self, active):
        if sys.platform != 'win32':
            return
        import ctypes
        from ctypes import wintypes
        fn = ctypes.windll.user32.SetWindowPos
        fn.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT
        ]
        fn.restype = wintypes.BOOL
        fn(int(self.winId()), -1 if active else -2, 0, 0, 0, 0, 0x0013)

    def changeEvent(self, event):
        super().changeEvent(event)
        if self.fixed_mode and event.type() == QEvent.Type.ActivationChange:
            self.update_fixed_stacking(self.isActiveWindow())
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

    def enable_native_resize(self):
        # Frameless Qt windows can lack the Win32 sizing style even when
        # WM_NCHITTEST returns a sizing edge. Keep the custom client frame.
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        get_style = user32.GetWindowLongW
        get_style.argtypes = [wintypes.HWND, ctypes.c_int]
        get_style.restype = ctypes.c_long
        set_style = user32.SetWindowLongW
        set_style.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        set_style.restype = ctypes.c_long
        hwnd = int(self.winId())
        style = get_style(hwnd, -16)
        desired = style & ~0x00040000 if self.fixed_mode else style | 0x00040000
        if desired != style:  # WS_THICKFRAME
            set_style(hwnd, -16, desired)
            refresh = user32.SetWindowPos
            refresh.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
            refresh.restype = wintypes.BOOL
            refresh(hwnd, None, 0, 0, 0, 0, 0x0037)  # FRAMECHANGED, no move/size/z-order/activation

    def nativeEvent(self, event_type, message):
        if sys.platform == 'win32':
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if self.fixed_mode and msg.message == 0x0024:  # WM_GETMINMAXINFO
                class MINMAXINFO(ctypes.Structure):
                    _fields_ = [(name, wintypes.POINT) for name in (
                        'ptReserved', 'ptMaxSize', 'ptMaxPosition',
                        'ptMinTrackSize', 'ptMaxTrackSize')]
                info = MINMAXINFO.from_address(int(msg.lParam))
                dpi = self.devicePixelRatioF()
                minimum = math.ceil(self.base_min_height * dpi)
                info.ptMinTrackSize.x = max(1, round(minimum * self.fixed_ratio))
                info.ptMinTrackSize.y = minimum
                # Override Windows' monitor-sized tracking limit, not the
                # separate double-click fit-to-screen calculation.
                limit = 16777215
                max_h = max(1, int(limit / max(1.0, self.fixed_ratio)))
                info.ptMaxTrackSize.x = max(1, round(max_h * self.fixed_ratio))
                info.ptMaxTrackSize.y = max_h
                return True, 0
            if self.fixed_mode and msg.message == 0x0112 and (int(msg.wParam) & 0xfff0) not in (0xf000, 0xf010):
                return True, 0
            if msg.message == 0x0083 and not self.isMaximized() and not self.isFullScreen():
                # The entire normal window remains client area, including
                # the existing custom one-pixel border.
                return True, 0
            if self.fixed_mode and msg.message == 0x0084:
                return True, 1  # HTCLIENT: custom mouse resizing, no native Snap
            if msg.message == 0x0084 and not self.isMaximized() and not self.isFullScreen():  # WM_NCHITTEST
                rect = wintypes.RECT()
                if ctypes.windll.user32.GetWindowRect(msg.hWnd, ctypes.byref(rect)):
                    x = ctypes.c_short(msg.lParam & 0xffff).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
                    border = max(8, round(8 * self.devicePixelRatioF()))
                    left, right = x < rect.left + border, x >= rect.right - border
                    top, bottom = y < rect.top + border, y >= rect.bottom - border
                    hit = (13 if left else 14 if right else 12) if top else (16 if left else 17 if right else 15) if bottom else 10 if left else 11 if right else 0
                    if hit:
                        return True, hit
        return super().nativeEvent(event_type, message)

    def fit(self):
        if self.fixed_mode:
            return
        self.slider.setValue(100)
        self.gallery.offset = QPointF()
        self.gallery.update()

    def reopen_last_folder(self):
        if self.last_folder:
            self.load_folder(self.last_folder, add_recent=self.last_add_recent)

    def register_menu_shortcut(self, action, sequence):
        action.setShortcut(QKeySequence(sequence))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.setAutoRepeat(False)
        self.addAction(action)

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

    def jump(self):
        if not self.pages:
            return
        dialog = StyledDialog(self, 'Jump to')
        form = QFormLayout(dialog.body)
        scope = QComboBox()
        scope.addItems(['Current subfolder', 'Overall folder'])
        form.addRow('Scope', scope)
        page = QSpinBox()
        form.addRow('Page', page)
        page_info = self.pages[self.index]
        local, total = page_info.local, page_info.total
        start = self.index - local + 1
        def update_scope(i):
            page.setRange(1, total if i == 0 else len(self.pages))
            page.setValue(local if i == 0 else self.index + 1)
        scope.currentIndexChanged.connect(update_scope)
        update_scope(0)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        form.addRow(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec():
            self.show_page((start if scope.currentIndex() == 0 else 0) + page.value() - 1)

    def choose_folder(self):
        if not self.pages:
            return
        dialog = StyledDialog(self, 'Folders')
        dialog.resize(460, 420)
        layout = QVBoxLayout(dialog.body)
        search = QLineEdit()
        search.setPlaceholderText("Search folders…")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        listing = QListWidget()
        listing.setTextElideMode(Qt.TextElideMode.ElideRight)
        listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listing.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        layout.addWidget(listing)
        for name, index in self.folder_entries:
            item = QListWidgetItem(name)
            item.setToolTip(name)
            item.setData(Qt.ItemDataRole.UserRole, index)
            listing.addItem(item)
        listing.setCurrentRow(self.pages[self.index].group)
        listing.scrollToItem(listing.currentItem())
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)

        def update_ok():
            item = listing.currentItem()
            ok.setEnabled(item is not None and not item.isHidden())

        def filter_folders(text):
            query = text.strip().casefold()
            current = listing.currentItem()
            first = None
            for row in range(listing.count()):
                item = listing.item(row)
                matches = query in item.text().casefold()
                item.setHidden(not matches)
                if matches and first is None:
                    first = item
            if current is None or current.isHidden():
                listing.setCurrentItem(first)
                if first is None:
                    listing.setCurrentRow(-1)
            if listing.currentItem() is not None:
                listing.scrollToItem(listing.currentItem())
            update_ok()

        search.textChanged.connect(filter_folders)
        listing.currentItemChanged.connect(lambda *_: update_ok())
        update_ok()
        search.setFocus()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        listing.itemDoubleClicked.connect(lambda _: dialog.accept())
        if dialog.exec() and listing.currentItem() and not listing.currentItem().isHidden():
            self.show_page(listing.currentItem().data(Qt.ItemDataRole.UserRole))
            self.gallery.setFocus()

    def choose_file(self):
        if not self.pages:
            return
        dialog = StyledDialog(self, 'Files')
        dialog.resize(650, 460)
        layout = QVBoxLayout(dialog.body)
        scope_row = QHBoxLayout()
        scope_row.addWidget(QLabel('Folder:'))
        scope = QComboBox()
        scope.addItem('Entire collection', -1)
        for group, (name, _) in enumerate(self.folder_entries):
            scope.addItem(name, group)
        scope_row.addWidget(scope, 1)
        layout.addLayout(scope_row)
        search = QLineEdit()
        search.setPlaceholderText('Search filenames…')
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        listing = QListWidget()
        listing.setTextElideMode(Qt.TextElideMode.ElideRight)
        listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listing.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        listing.setUniformItemSizes(True)
        layout.addWidget(listing, 1)
        role = Qt.ItemDataRole.UserRole
        rows = []
        for index, page_info in enumerate(self.pages):
            path, group, pdf_page = page_info.path, page_info.group, page_info.pdf_page
            if pdf_page not in (None, 0):
                continue
            folder = self.folder_entries[group][0]
            item = QListWidgetItem(f'{path.name} — {folder} — #{index + 1}')
            item.setToolTip(f'{path}\nOverall page: {index + 1}')
            item.setData(role, index)
            listing.addItem(item)
            rows.append((item, group, path.name.casefold()))
        current_path = self.pages[self.index].path
        for item, _, _ in rows:
            if self.pages[item.data(role)].path == current_path:
                listing.setCurrentItem(item)
                break
        footer = QHBoxLayout()
        count = QLabel()
        footer.addWidget(count)
        footer.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        footer.addWidget(buttons)
        layout.addLayout(footer)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setDefault(True)

        def update_ok():
            item = listing.currentItem()
            ok.setEnabled(item is not None and not item.isHidden())

        def filter_files():
            query = search.text().strip().casefold()
            group = scope.currentData()
            current = listing.currentItem()
            first = None
            matches = 0
            listing.setUpdatesEnabled(False)
            try:
                for item, file_group, filename in rows:
                    # A physical folder includes PDFs stored directly inside it;
                    # a virtual PDF folder matches only that document.
                    matches_scope = group == -1 or group == file_group
                    if not matches_scope:
                        scope_page = self.pages[self.folder_entries[group][1]]
                        file_path = self.pages[item.data(role)].path
                        matches_scope = scope_page.pdf_page is None and file_path.parent == scope_page.path.parent
                    visible = matches_scope and query in filename
                    item.setHidden(not visible)
                    if visible:
                        matches += 1
                        if first is None:
                            first = item
                if current is None or current.isHidden():
                    if first is None:
                        listing.setCurrentRow(-1)
                    else:
                        listing.setCurrentItem(first)
                if listing.currentItem() is not None:
                    listing.scrollToItem(listing.currentItem())
            finally:
                listing.setUpdatesEnabled(True)
            count.setText(f'{matches} of {len(rows)} files')
            update_ok()

        def accept_selection():
            if ok.isEnabled():
                dialog.accept()

        scope.currentIndexChanged.connect(lambda _: filter_files())
        search.textChanged.connect(lambda _: filter_files())
        listing.currentItemChanged.connect(lambda *_: update_ok())
        buttons.accepted.connect(accept_selection)
        buttons.rejected.connect(dialog.reject)
        listing.itemDoubleClicked.connect(lambda _: accept_selection())
        filter_files()
        search.setFocus()
        if dialog.exec() and listing.currentItem() and not listing.currentItem().isHidden():
            self.show_page(listing.currentItem().data(role))
            self.gallery.setFocus()

    def keybinds(self):
        dialog = StyledDialog(self, 'Keybinds')
        form = QFormLayout(dialog.body)
        fields = {}
        values = self.bindings.copy()
        def refresh():
            for k, f in fields.items():
                f.setText(binding_name(values[k]))
        def capture(k):
            prompt = BindCapture(dialog)
            if prompt.exec():
                values[k] = prompt.value
                refresh()
        for k, label in [
            ('zoom', 'Zoom modifier'),
            ('pan', 'Panning'),
            ('vertical', 'Vertical panning modifier'),
            ('horizontal', 'Horizontal panning modifier'),
            ('play', 'Play / Pause'),
            ('prev_frame', 'Previous animation frame'),
            ('next_frame', 'Next frame'),
            ('mute', 'Mute / Unmute')
        ]:
            field = QPushButton()
            field.setMinimumWidth(150)
            field.clicked.connect(lambda checked=False, k=k: capture(k))
            form.addRow(label, field)
            fields[k] = field
        refresh()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.RestoreDefaults)
        form.addRow(buttons)
        def save():
            assigned = [v for v in values.values() if v]
            if len(set(assigned)) != len(assigned):
                notice(dialog, 'Keybinds', 'Choose distinct keys for each action.')
                return
            if any(values[k] and not values[k].startswith('Key:') for k in ('play', 'prev_frame', 'next_frame', 'mute')):
                notice(dialog, 'Keybinds', 'Playback shortcuts require a keyboard key.')
                return
            self.bindings = values.copy()
            self.refresh_animation_shortcuts()
            self.gallery.bindings = self.bindings
            self.gallery.wheel = 0
            self.gallery.mode = None
            self.gallery.held.clear()
            for k, v in values.items():
                self.settings.setValue('keys/' + k, v)
            dialog.accept()
        def restore():
            values.update(DEFAULTS)
            refresh()
        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(restore)
        dialog.exec()
        self.gallery.setFocus()

    def refresh_animation_shortcuts(self):
        for shortcut in self.animation_shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self.animation_shortcuts = []
        for key, callback in (('play', self.toggle_animation),
                              ('prev_frame', lambda: self.step_animation(-1)),
                              ('next_frame', lambda: self.step_animation(1))):
            value = self.bindings.get(key, '')
            if value.startswith('Key:'):
                shortcut = QShortcut(QKeySequence(int(value[4:])), self)
                shortcut.setAutoRepeat(False)
                shortcut.activated.connect(callback)
                self.animation_shortcuts.append(shortcut)
        self.mute_shortcut = None
        value = self.bindings.get('mute', '')
        if value.startswith('Key:'):
            self.mute_shortcut = QShortcut(QKeySequence(int(value[4:])), self)
            self.mute_shortcut.setAutoRepeat(False)
            self.mute_shortcut.activated.connect(self.toggle_mute)
            self.animation_shortcuts.append(self.mute_shortcut)
        self.sync_playback_bar()

    def update_play_button(self):
        playing = self.video.playbackState() == QMediaPlayer.PlaybackState.PlayingState if self.video is not None else self.animation_playing
        self.play_button.setIcon(self.playback_icon("pause" if playing else "play"))
        label = 'Pause' if playing else 'Play'
        self.play_button.setToolTip(label)
        self.play_button.setAccessibleName(label)

    def playback_icon(self, kind):
        names = {'play': 'play', 'pause': 'pause', 'restart': 'skip-back'}
        return self.media_icon(names[kind])

    def update_loop_icon(self, enabled):
        self.loop_button.setIcon(self.media_icon('repeat' if enabled else 'repeat-off'))

    def media_icon(self, name):
        if not hasattr(self, '_media_icons'):
            self._media_icons = {}
        if name not in self._media_icons:
            self._media_icons[name] = QIcon(str(ROOT / 'assets' / 'icons' / (name + '.svg')))
        return self._media_icons[name]

    def sync_playback_bar(self):
        active = (bool(self.animation_durations) or self.video is not None) and not self.fixed_mode
        self.playback_bar.setVisible(active and not self.gallery.fullscreen)
        for shortcut in self.animation_shortcuts:
            shortcut.setEnabled(active)
        video_active = self.video is not None and not self.fixed_mode
        if self.mute_shortcut is not None:
            self.mute_shortcut.setEnabled(video_active)
        for shortcut in self.volume_shortcuts:
            shortcut.setEnabled(video_active)
        self.mute_button.setVisible(video_active)
        self.volume_slider.setVisible(video_active)

    def stop_animation(self):
        self.stop_video()
        self.animation_timer.stop()
        if self.animation is not None:
            self.animation.stop()
            self.video = None
        self.video_sink = None
        self.video_audio = None
        self.volume = max(0, min(100, self.settings.value('video/volume', 100, type=int)))
        self.muted = self.settings.value('video/muted', False, type=bool)
        self.animation = None
        self.animation_durations = []
        self.animation_playing = False
        self.animation_waiting = False
        self.sync_playback_bar()

    def start_animation(self, path):
        session = AnimationSession(path)
        self.animation = session
        session.ready.connect(self.animation_ready, Qt.ConnectionType.QueuedConnection)
        session.frame.connect(self.animation_frame, Qt.ConnectionType.QueuedConnection)
        session.failed.connect(self.animation_failed, Qt.ConnectionType.QueuedConnection)
        session.start()

    @Slot(object, object)
    def animation_ready(self, durations, starts):
        if self.sender() is not self.animation or not durations:
            return
        self.animation_durations = durations
        self.animation_starts = starts
        self.animation_playing = True
        self.loop_button.setChecked(True)
        self.timeline.blockSignals(True)
        self.timeline.setRange(0, min(starts[-1], 2147483647))
        self.timeline.setValue(0)
        self.timeline.blockSignals(False)
        self.update_play_button()
        self.sync_playback_bar()
        self.request_animation_frame(0)

    @Slot(str)
    def animation_failed(self, message):
        if self.sender() is self.animation:
            self.stop_animation()
            self.status.setToolTip('Animation decoding failed: ' + message)
            if self.pages:
                self.record_issue(self.pages[self.index].path, 'Animation decoding failed: ' + message)

    def request_animation_frame(self, index):
        if not self.animation_durations:
            return
        self.animation_timer.stop()
        self.animation_serial += 1
        self.animation_waiting = True
        self.animation.seek(self.animation_serial, index)

    @Slot(int, int, QImage)
    def animation_frame(self, serial, index, image):
        if self.sender() is not self.animation or serial != self.animation_serial:
            return
        self.animation_waiting = False
        self.animation_index = index
        self.gallery.pix = QPixmap.fromImage(image)
        self.gallery.invalidate()
        self.update_resize_limits()
        elapsed = self.animation_starts[index]
        self.timeline.blockSignals(True)
        if not self.timeline.isSliderDown():
            self.timeline.setValue(elapsed)
        self.timeline.blockSignals(False)
        def stamp(ms):
            return f'{ms // 60000}:{ms // 1000 % 60:02d}'
        self.time_label.setText(f'{stamp(elapsed)} / {stamp(self.animation_starts[-1])}')
        self.resume_animation_timer()

    def resume_animation_timer(self):
        if self.animation_durations and self.animation_playing and not self.animation_waiting and not self.timeline.isSliderDown():
            self.animation_timer.start(self.animation_durations[self.animation_index])

    def animation_tick(self):
        if not self.animation_playing or not self.animation_durations:
            return
        index = self.animation_index + 1
        if index == len(self.animation_durations):
            if not self.loop_button.isChecked():
                self.animation_playing = False
                self.update_play_button()
                self.timeline.blockSignals(True)
                self.timeline.setValue(self.timeline.maximum())
                self.timeline.blockSignals(False)
                return
            index = 0
        self.request_animation_frame(index)

    def toggle_animation(self):
        if self.video is not None and not self.fixed_mode:
            if self.video.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                self.video.pause()
            else:
                if self.video.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                    self.video.setPosition(0)
                self.video.play()
            return
        if self.fixed_mode or not self.animation_durations:
            return
        self.animation_playing = not self.animation_playing
        self.update_play_button()
        if not self.animation_playing:
            self.animation_timer.stop()
        elif self.animation_index == len(self.animation_durations) - 1 and not self.loop_button.isChecked():
            self.request_animation_frame(0)
        else:
            self.resume_animation_timer()

    def seek_animation(self, ms):
        if self.video is not None:
            self.video.setPosition(ms)
            return
        if self.animation_durations:
            index = min(len(self.animation_durations) - 1, bisect.bisect_right(self.animation_starts, ms) - 1)
            self.request_animation_frame(index)

    def step_animation(self, direction):
        if self.video is not None:
            if not self.fixed_mode and self.video.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.video.pause()
                self.video.setPosition(max(0, min(self.video.duration(), self.video.position() + direction * self.video_frame_ms)))
            return
        if not self.fixed_mode and self.animation_durations and not self.animation_playing:
            self.request_animation_frame(max(0, min(len(self.animation_durations) - 1, self.animation_index + direction)))

    def update_volume_controls(self):
        self.mute_button.setIcon(self.media_icon('volume-off' if self.muted else 'volume-on'))
        self.mute_button.setToolTip('Unmute' if self.muted else 'Mute')
        self.volume_slider.setToolTip(f'Volume: {self.volume}%')

    def set_volume(self, value):
        self.volume = max(0, min(100, value))
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(self.volume)
        self.volume_slider.blockSignals(False)
        if self.video_audio is not None:
            self.video_audio.setVolume(self.volume / 100)
        self.settings.setValue('video/volume', self.volume)
        self.update_volume_controls()

    def toggle_mute(self):
        if self.video is None or self.fixed_mode:
            return
        self.muted = not self.muted
        self.video_audio.setMuted(self.muted)
        self.settings.setValue('video/muted', self.muted)
        self.update_volume_controls()

    def update_video_loop(self, enabled):
        if self.video is not None:
            self.video.setLoops(-1 if enabled else 1)

    def restart_media(self):
        if self.video is not None:
            self.video.setPosition(0)
        else:
            self.request_animation_frame(0)

    def start_video(self, path):
        player = QMediaPlayer(self)
        self.video = player
        self.video_frame_ms = 40
        self.video_audio = QAudioOutput(player)
        self.video_audio.setVolume(self.volume / 100)
        self.video_audio.setMuted(self.muted)
        self.video_sink = QVideoSink(player)
        player.setAudioOutput(self.video_audio)
        player.setVideoOutput(self.video_sink)
        self.video_sink.videoFrameChanged.connect(self.video_frame)
        player.positionChanged.connect(self.video_position)
        player.durationChanged.connect(self.video_duration)
        player.playbackStateChanged.connect(self.video_state)
        player.errorOccurred.connect(self.video_error)
        self.loop_button.setChecked(True)
        self.update_video_loop(True)
        self.timeline.blockSignals(True)
        self.timeline.setRange(0, 0)
        self.timeline.blockSignals(False)
        self.time_label.setText('0:00 / 0:00')
        self.sync_playback_bar()
        player.setSource(QUrl.fromLocalFile(str(path)))
        player.play()

    def stop_video(self):
        player = self.video
        if player is None:
            return
        self.video = None
        self.video_sink = None
        self.video_audio = None
        player.stop()
        player.setSource(QUrl())
        player.deleteLater()

    def video_frame(self, frame):
        if self.sender() is not self.video_sink or not frame.isValid():
            return
        image = frame.toImage()
        if image.isNull():
            return
        if frame.endTime() > frame.startTime() >= 0:
            self.video_frame_ms = max(1, round((frame.endTime() - frame.startTime()) / 1000))
        first = self.gallery.pix.isNull()
        self.gallery.pix = QPixmap.fromImage(image)
        self.gallery.invalidate()
        if first:
            self.update_resize_limits()

    def video_position(self, position):
        if self.sender() is not self.video:
            return
        self.timeline.blockSignals(True)
        if not self.timeline.isSliderDown():
            self.timeline.setValue(min(position, self.timeline.maximum()))
        self.timeline.blockSignals(False)
        def stamp(ms):
            return f'{ms // 60000}:{ms // 1000 % 60:02d}'
        self.time_label.setText(f'{stamp(position)} / {stamp(self.video.duration())}')

    def video_duration(self, duration):
        if self.sender() is self.video:
            self.timeline.blockSignals(True)
            self.timeline.setRange(0, min(duration, 2147483647))
            self.timeline.blockSignals(False)
            self.video_position(self.video.position())

    def video_state(self, state):
        if self.sender() is self.video:
            self.update_play_button()

    def video_error(self, error, message):
        if self.sender() is self.video:
            self.gallery.error = 'Video playback failed: ' + message
            self.gallery.invalidate()
            self.status.setToolTip(message)
            if self.pages:
                self.record_issue(self.pages[self.index].path, message or "Video playback failed.")

    def change_zoom(self, v):
        self.size.setText(f'{v}%')
        self.gallery.set_zoom(v)

    def navigate_page(self, direction):
        if self.fixed_mode or not self.pages:
            return
        target = self.index + direction
        if not 0 <= target < len(self.pages):
            if sys.platform == "win32":
                import winsound
                try:
                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
                except RuntimeError:
                    QApplication.beep()
            else:
                QApplication.beep()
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

    def cache_usage(self):
        # Count decoded cache and a conservative allowance for the displayed pixmap.
        pix = self.gallery.pix
        return sum(im.sizeInBytes() for im in self.cache.values()) + pix.width() * pix.height() * 4

    def trim_cache(self):
        while self.cache_usage() > self.cache_budget:
            candidates = [i for i in self.cache if i != self.index]
            if not candidates:
                break
            victim = max(candidates, key=lambda i: abs(i - self.index))
            del self.cache[victim]
            self.skipped.add(victim)

    def refresh_memory_budget(self):
        target = memory_budget()
        previous = self.cache_budget
        self.cache_budget = min(target, previous + 64 * MIB)
        if self.cache_budget < previous:
            self.pool.invalidate()
            for job in self.pending.values():
                if job.allowance is not None and job.index != self.index:
                    job.cancelled.set()
        elif self.cache_budget > previous:
            self.skipped.clear()
        self.trim_cache()
        self.schedule()

    def schedule(self):
        if self.closing or self.scan_cancel is not None or not self.pages:
            return
        wanted = [i for i in (self.index, self.index + 1, self.index - 1,
                              self.index + 2, self.index - 2) if 0 <= i < len(self.pages)]
        for key, job in self.pending.items():
            if key[0] != self.generation or key[1] not in wanted:
                job.cancelled.set()
        for i in list(self.cache):
            if i not in wanted:
                del self.cache[i]
        self.trim_cache()
        current = self.index
        key = (self.generation, current)
        needs_current = not is_video(self.pages[current].path) and current not in self.cache
        if needs_current:
            # Do not launch speculative work while a requested page is outstanding.
            for k, job in self.pending.items():
                if k != key:
                    job.cancelled.set()
            if key not in self.pending and len(self.pending) < 2:
                self.start_decode(current, None)
            return
        # One speculative job at a time reserves the remaining budget; the other
        # worker slot stays available for immediate navigation.
        if self.pending:
            return
        allowance = self.cache_budget - self.cache_usage()
        if allowance <= 0:
            return
        for i in wanted[1:]:
            if is_video(self.pages[i].path) or i in self.cache or i in self.skipped:
                continue
            self.start_decode(i, allowance)
            break

    def start_decode(self, i, allowance):
        job = Decode(self.generation, i, self.pages[i].path, self.pages[i].pdf_page,
                     self.pdf_passwords.get(self.pages[i].path), allowance)
        job.signals.done.connect(self.decoded, Qt.ConnectionType.QueuedConnection)
        self.pending[(self.generation, i)] = job
        self.pool.start(job, 1 if allowance is None else 0)

    @Slot(int, int, QImage, str, bool)
    def decoded(self, generation, i, image, reason, cancelled):
        job = self.pending.pop((generation, i), None)
        if self.closing:
            return
        if generation == self.generation and 0 <= i < len(self.pages):
            cancelled = cancelled or (job is not None and job.cancelled.is_set())
            if cancelled:
                if i != self.index:
                    self.skipped.add(i)
            else:
                if reason:
                    self.record_issue(self.pages[i].path, reason)
                if abs(i - self.index) <= 2:
                    self.cache[i] = image
                    if i == self.index and not self.animation_durations:
                        self.gallery.load(self.pages[i].path, image)
                        self.update_resize_limits()
                    self.trim_cache()
        self.schedule()

    def record_issue(self, path, reason):
        self.issues[str(path)] = reason
        self.issues_action.setText(f'Unreadable files… ({len(self.issues)})')
        self.issues_action.setEnabled(True)

    def show_issues(self):
        dialog = StyledDialog(self, 'Unreadable files')
        dialog.resize(650, 350)
        layout = QVBoxLayout(dialog.body)
        layout.addWidget(QLabel(f'{len(self.issues)} file(s) or folders could not be fully loaded.'))
        items = QListWidget()
        for path, reason in self.issues.items():
            item = QListWidgetItem(path + '\n' + reason)
            item.setToolTip(path + '\n' + reason)
            items.addItem(item)
        layout.addWidget(items)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    def clear_pdf_passwords(self):
        dialog = StyledDialog(self, 'Clear saved PDF passwords')
        layout = QVBoxLayout(dialog.body)
        layout.addWidget(QLabel('Remove all permanently saved PDF passwords?'))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Yes | QDialogButtonBox.StandardButton.No)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.remove('pdfPasswords')
            self.settings.sync()

    @Slot(int, object)
    def handle_password_request(self, generation, request):
        try:
            if generation != self.generation or self.scan_cancel is None or self.scan_cancel.is_set():
                return
            path, key, previous = request['path'], request['key'], request['previous']
            if isinstance(previous, tuple):
                try:
                    encrypted = protect_password(previous[1].encode('utf-8'))
                    self.settings.setValue(key, base64.b64encode(encrypted).decode('ascii'))
                    self.settings.sync()
                    if self.settings.status() != QSettings.Status.NoError:
                        raise OSError('Unable to save settings.')
                except Exception:
                    notice(self, 'PDF password', 'Password accepted, but permanent encrypted storage failed. It will be remembered for this gallery only.')
                return
            if previous is None:
                saved = self.settings.value(key, '', type=str)
                if saved:
                    try:
                        request['password'] = protect_password(base64.b64decode(saved), True).decode('utf-8')
                        return
                    except Exception:
                        self.settings.remove(key)
            else:
                self.settings.remove(key)
            dialog = StyledDialog(self, 'PDF password required')
            dialog.resize(450, 160)
            layout = QVBoxLayout(dialog.body)
            label = QLabel(('Incorrect password. Try again.\n' if previous else '') + str(path))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
            field = QLineEdit()
            field.setEchoMode(QLineEdit.EchoMode.Password)
            layout.addWidget(field)
            layout.addWidget(QLabel('Successful passwords are saved encrypted locally.'))
            buttons = QDialogButtonBox()
            unlock = buttons.addButton('Unlock', QDialogButtonBox.ButtonRole.AcceptRole)
            buttons.addButton('Skip', QDialogButtonBox.ButtonRole.RejectRole)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            field.returnPressed.connect(dialog.accept)
            unlock.setDefault(True)
            layout.addWidget(buttons)
            field.setFocus()
            if dialog.exec() == QDialog.DialogCode.Accepted:
                request['password'] = field.text()
        finally:
            request['done'].set()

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
        self.folder_menu.setEnabled(False)
        self.files_action.setEnabled(False)
        self.jump_action.setEnabled(False)
        self.save_copy_action.setEnabled(False)
        self.copy_clipboard_action.setEnabled(False)
        self.explorer_action.setEnabled(False)
        self.gallery.setFocus()

    def open_in_explorer(self):
        if self.fixed_mode or sys.platform != 'win32' or not 0 <= self.index < len(self.pages):
            return
        path = self.pages[self.index].path
        if not path.is_file():
            notice(self, 'Open in Explorer', 'The original file no longer exists.')
            return
        try:
            # Select the source file using its native Windows Shell item ID.
            # Every virtual PDF page points to the same original document.
            import ctypes
            from ctypes import wintypes

            shell = ctypes.windll.shell32
            ole = ctypes.windll.ole32
            parse = shell.SHParseDisplayName
            parse.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                              ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD)]
            parse.restype = ctypes.c_long
            select = shell.SHOpenFolderAndSelectItems
            select.argtypes = [ctypes.c_void_p, wintypes.UINT,
                               ctypes.c_void_p, wintypes.DWORD]
            select.restype = ctypes.c_long
            free = ole.CoTaskMemFree
            free.argtypes = [ctypes.c_void_p]
            free.restype = None
            initialize = ole.CoInitializeEx
            initialize.argtypes = [ctypes.c_void_p, wintypes.DWORD]
            initialize.restype = ctypes.c_long
            uninitialize = ole.CoUninitialize
            uninitialize.argtypes = []
            uninitialize.restype = None

            status = initialize(None, 2)
            if status < 0 and status != -2147417850:  # RPC_E_CHANGED_MODE
                raise OSError(f'COM initialization failed (0x{status & 0xffffffff:08X})')
            pidl = ctypes.c_void_p()
            try:
                result = parse(os.path.normpath(os.path.abspath(path)), None,
                               ctypes.byref(pidl), 0, None)
                if result < 0 or not pidl.value:
                    raise OSError(f'Could not resolve file (0x{result & 0xffffffff:08X})')
                result = select(pidl, 0, None, 0)
                if result < 0:
                    raise OSError(f'Could not select file (0x{result & 0xffffffff:08X})')
            finally:
                if pidl.value:
                    free(pidl)
                if status >= 0:
                    uninitialize()
        except OSError as exc:
            notice(self, 'Open in Explorer', f'Could not open Explorer: {exc}')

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

    def open_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Select parent folder')
        if path:
            self.load_folder(path)

    def dropped_image(self, event):
        mime = event.mimeData()
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if Path(path).is_file() and (is_video(Path(path)) or is_pdf(Path(path)) or is_psd(Path(path)) or Path(path).suffix.lower() == '.apng' or QImageReader(path).canRead()):
                return path
        return None

    def dragEnterEvent(self, event):
        if self.dropped_image(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        path = self.dropped_image(event)
        if path:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.open_image(path)
        else:
            event.ignore()

    def open_image(self, path):
        image = Path(os.path.abspath(path))
        if not image.is_file() or not (is_video(image) or is_pdf(image) or is_psd(image) or image.suffix.lower() == '.apng' or QImageReader(str(image)).canRead()):
            notice(self, 'Open image', 'The selected file is not a readable image.')
            return
        self.load_folder(str(image.parent), add_recent=False, initial_image=image)

    def load_folder(self, path, startup=False, add_recent=True, initial_image=None):
        if not Path(path).is_dir():
            if not startup:
                notice(self, 'Open parent folder', 'Folder is no longer available.')
            return
        path = os.path.abspath(path)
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
        self.gallery.error = 'Scanning…'
        self.gallery.invalidate()
        self.status.setText('Scanning…')
        self.update_bottom_items()
        generation = self.generation
        cancelled = threading.Event()
        self.scan_cancel = cancelled
        formats = {bytes(x).decode().lower() for x in QImageReader.supportedImageFormats()}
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
            except Exception as exc:
                result = str(exc)
            if not cancelled.is_set():
                try:
                    self.scan_finished.emit(generation, result)
                except RuntimeError:
                    pass
        threading.Thread(target=worker, daemon=True).start()

    @Slot(int, object)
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

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationDisplayName("Simple Folder Gallery")
    app.setWindowIcon(application_icon())
    app.setStyle("Fusion")
    palette = QPalette()
    R = QPalette.ColorRole
    for role, color in {
        R.Window: '#242424', R.WindowText: '#dddddd',
        R.Base: '#191919', R.AlternateBase: '#303030',
        R.Text: '#dddddd', R.Button: '#303030', R.ButtonText: '#dddddd',
        R.Highlight: '#454545', R.HighlightedText: '#ffffff',
        R.ToolTipBase: '#303030', R.ToolTipText: '#eeeeee',
        R.Light: '#505050', R.Midlight: '#404040', R.Mid: '#383838',
        R.Dark: '#191919', R.Shadow: '#101010',
        R.Link: '#80b5ed', R.PlaceholderText: '#888888',
    }.items():
        palette.setColor(role, QColor(color))
    for role in (R.WindowText, R.Text, R.ButtonText, R.HighlightedText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor('#777777'))
    app.setPalette(palette)
    window = Window(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    try:
        exit_code = app.exec()
    finally:
        window.pool.shutdown()
    sys.exit(exit_code)
