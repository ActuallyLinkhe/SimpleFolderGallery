"""Lightweight search rows and a filtered Qt list model."""
from dataclasses import dataclass
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


@dataclass(frozen=True, slots=True)
class SearchRow:
    label: str
    tooltip: str
    page: int
    name: str
    scopes: tuple = ()


def folder_rows(entries):
    return [SearchRow(name, name, index, name.casefold()) for name, index in entries]


def file_rows(pages, entries):
    physical = {}
    for group, (_, index) in enumerate(entries):
        page = pages[index]
        if page.pdf_page is None:
            physical.setdefault(page.path.parent, []).append(group)
    rows = []
    for index, page in enumerate(pages):
        if page.pdf_page not in (None, 0):
            continue
        path = page.path
        scopes = tuple(dict.fromkeys((page.group, *physical.get(path.parent, ()))))
        rows.append(SearchRow(f'{path.name} — {entries[page.group][0]} — #{index + 1}',
                              f'{path}\nOverall page: {index + 1}', index,
                              path.name.casefold(), scopes))
    return rows


class SearchModel(QAbstractListModel):
    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.rows = tuple(rows)
        self.visible = tuple(range(len(rows)))
        self.by_scope = {}
        for i, row in enumerate(rows):
            for scope in row.scopes:
                self.by_scope.setdefault(scope, []).append(i)
        self.query = ('', -1)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.visible)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.visible):
            return None
        row = self.rows[self.visible[index.row()]]
        if role == Qt.ItemDataRole.DisplayRole:
            return row.label
        if role == Qt.ItemDataRole.ToolTipRole:
            return row.tooltip
        if role == Qt.ItemDataRole.UserRole:
            return row.page
        return None

    def index_for_page(self, page):
        for i, source in enumerate(self.visible):
            if self.rows[source].page == page:
                return self.index(i, 0)
        return QModelIndex()

    def filter(self, text, scope=-1):
        query = text.strip().casefold()
        if (query, scope) == self.query:
            return
        candidates = range(len(self.rows)) if scope == -1 else self.by_scope.get(scope, ())
        visible = tuple(i for i in candidates if query in self.rows[i].name)
        self.query = (query, scope)
        if visible != self.visible:
            self.beginResetModel()
            self.visible = visible
            self.endResetModel()
