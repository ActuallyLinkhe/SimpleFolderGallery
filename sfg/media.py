"""Media discovery, decoding and PDF document lifetime helpers."""
import hashlib
import struct
from PIL import Image, ImageMath
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter
from PySide6.QtPdf import QPdfDocument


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
def is_video(path):
    return path.suffix.lower() in VIDEO_EXTENSIONS


ANIMATION_EXTENSIONS = {'.gif', '.webp', '.png', '.apng'}


def animation_candidate(path):
    return path.suffix.lower() in ANIMATION_EXTENSIONS


def password_key(path):
    # Content identity lets renamed or moved copies reuse the same password.
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return 'pdfPasswords/' + digest.hexdigest()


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


def indexed_media(path, formats):
    """Extension-only discovery: never open ordinary media during scanning."""
    suffix = path.suffix.lower()
    return (suffix in VIDEO_EXTENSIONS or suffix in {'.pdf', '.psd', '.apng'}
            or suffix.lstrip('.') in formats)


def can_open_media(path):
    """Preserve explicit-open validation, including Qt content detection."""
    return path.is_file() and (is_video(path) or is_pdf(path) or is_psd(path)
                              or path.suffix.lower() == '.apng'
                              or QImageReader(str(path)).canRead())


def supported_image_formats():
    return {bytes(x).decode().lower() for x in QImageReader.supportedImageFormats()}


def rgba_image(source):
    rgba = source.convert('RGBA')
    w, h = rgba.size
    return QImage(rgba.tobytes(), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()


def decode_image(path, pdf_page=None, document=None):
    """Return the decoded image and any reader error; caller owns cancellation."""
    if pdf_page is not None:
        return (render_pdf_page(document, pdf_page) if document is not None else QImage()), ''
    if path.suffix.lower() == '.apng':
        with Image.open(path) as source:
            return rgba_image(source), ''
    if is_psd(path):
        return render_psd(path), ''
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    return image, reader.errorString() if image.isNull() else ''
