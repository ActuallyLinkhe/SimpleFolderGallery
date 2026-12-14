"""Scanner for Simple Folder Gallery."""
import os
import re
from PySide6.QtPdf import QPdfDocument
from pathlib import Path
from sfg import media
from sfg.media import is_pdf, password_key, pdf_page_count
from sfg.models import Page


def natural(s):
    return tuple((1, int(x)) if x.isdigit() else (0, x.casefold()) for x in re.split(r'(\d+)', s))


def folder_key(s):
    m = re.match(r'^\[(\d+)(?:-(\d+))?\]', s)
    return (int(m[1]), int(m[2] or - 1), natural(s)) if m else (float('inf'), 0, natural(s))


def page_key(p):
    m = re.search(r'(\d+)$', p.stem)
    return (int(m[1]) if m else float('inf'), natural(p.name))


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
            if media.indexed_media(Path(name), formats):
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

