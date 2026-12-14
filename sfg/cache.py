"""Cache for Simple Folder Gallery."""
import threading
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage
from sfg import media
from sfg.media import PdfDocumentCache, decode_estimate, is_video
from sfg.platform import MIB, memory_budget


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
            image, reader_reason = media.decode_image(self.path, self.pdf_page, document)
            if reader_reason:
                reason = reader_reason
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


class CacheMixin:
    """Main-window operations for cache; state is owned by Window."""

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

