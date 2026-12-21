"""Window dialogs for Simple Folder Gallery."""
import base64
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from sfg.dialogs import BindCapture, StyledDialog, notice
from sfg.platform import protect_password
from sfg.search import SearchModel, folder_rows, file_rows
from sfg.settings import DEFAULTS, binding_name, valid_binding


class DialogMixin:
    """Main-window operations for dialogs; state is owned by Window."""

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

    def _search_dialog(self, files):
        if not self.pages:
            return
        dialog = StyledDialog(self, 'Files' if files else 'Folders')
        dialog.resize(650, 460) if files else dialog.resize(460, 420)
        layout = QVBoxLayout(dialog.body)
        scope = None
        if files:
            scope_row = QHBoxLayout()
            scope_row.addWidget(QLabel('Folder:'))
            scope = QComboBox()
            scope.addItem('Entire collection', -1)
            for group, (name, _) in enumerate(self.folder_entries):
                scope.addItem(name, group)
            scope_row.addWidget(scope, 1)
            layout.addLayout(scope_row)
        search = QLineEdit()
        search.setPlaceholderText('Search filenames…' if files else 'Search folders…')
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        listing = QListView()
        listing.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        listing.setTextElideMode(Qt.TextElideMode.ElideRight)
        listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listing.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        listing.setUniformItemSizes(True)
        layout.addWidget(listing, 1)
        rows = file_rows(self.pages, self.folder_entries) if files else folder_rows(self.folder_entries)
        model = SearchModel(rows, listing)
        listing.setModel(model)
        role = Qt.ItemDataRole.UserRole
        page = self.pages[self.index]
        initial = next((row.page for row in rows if self.pages[row.page].path == page.path), None) if files else self.folder_entries[page.group][1]
        listing.setCurrentIndex(model.index_for_page(initial))
        footer = QHBoxLayout()
        count = QLabel()
        if files:
            footer.addWidget(count)
            footer.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        footer.addWidget(buttons)
        layout.addLayout(footer)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if files:
            ok.setDefault(True)

        def update_ok():
            ok.setEnabled(listing.currentIndex().isValid())

        def filter_results():
            current = listing.currentIndex().data(role)
            model.filter(search.text(), scope.currentData() if files else -1)
            selected = model.index_for_page(current)
            if not selected.isValid():
                selected = model.index(0, 0)
            listing.setCurrentIndex(selected)
            if selected.isValid():
                listing.scrollTo(selected)
            count.setText(f'{model.rowCount()} of {len(rows)} files')
            update_ok()

        def accept_selection():
            if listing.currentIndex().isValid():
                dialog.accept()

        search.textChanged.connect(lambda _: filter_results())
        if files:
            scope.currentIndexChanged.connect(lambda _: filter_results())
        listing.selectionModel().currentChanged.connect(lambda *_: update_ok())
        buttons.accepted.connect(accept_selection)
        buttons.rejected.connect(dialog.reject)
        listing.doubleClicked.connect(lambda _: accept_selection())
        filter_results()
        search.setFocus()
        if dialog.exec() and listing.currentIndex().isValid():
            self.show_page(listing.currentIndex().data(role))
            self.gallery.setFocus()

    def choose_folder(self):
        self._search_dialog(False)

    def choose_file(self):
        self._search_dialog(True)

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
        def heading(text, separator=False):
            if separator:
                line = QFrame()
                line.setFrameShape(QFrame.Shape.HLine)
                line.setFrameShadow(QFrame.Shadow.Sunken)
                form.addRow(line)
            label = QLabel(text)
            font = label.font()
            font.setBold(True)
            label.setFont(font)
            form.addRow(label)

        def add_binding(k, label):
            field = QPushButton()
            field.setMinimumWidth(150)
            field.clicked.connect(lambda checked=False, k=k: capture(k))
            form.addRow(label, field)
            fields[k] = field

        heading('Mouse controls')
        form.addRow('Panning', QLabel('Middle mouse button'))
        add_binding('zoom', 'Scroll zoom modifier')
        add_binding('vertical', 'Vertical panning modifier')
        add_binding('horizontal', 'Horizontal panning modifier')
        add_binding('mouse_forward', 'Forward')
        add_binding('mouse_backward', 'Backward')
        click_navigation = QCheckBox('Enable mouse click navigation')
        click_navigation.setChecked(self.mouse_click_navigation)
        form.addRow(click_navigation)
        heading('Keyboard controls', separator=True)
        form.addRow('Show Fixed Image border', QLabel('Ctrl'))
        for key, label in (('forward', 'Forward'), ('backward', 'Backward'),
                           ('volume_up', 'Volume up'), ('volume_down', 'Volume down'),
                           ('keyboard_play', 'Play / Pause')):
            add_binding(key, label)
        heading('Media playback', separator=True)
        add_binding('play', 'Play / Pause')
        add_binding('prev_frame', 'Previous animation frame')
        add_binding('next_frame', 'Next frame')
        add_binding('mute', 'Mute / Unmute')
        refresh()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.RestoreDefaults)
        form.addRow(buttons)
        def save():
            assigned = [v for v in values.values() if v]
            if len(set(assigned)) != len(assigned):
                notice(dialog, 'Keybinds', 'Choose distinct keys for each action.')
                return
            if any(not valid_binding(k, v) for k, v in values.items()):
                notice(dialog, 'Keybinds', 'Choose a keyboard key for keyboard controls and a side mouse button for mouse navigation.')
                return
            self.bindings = values.copy()
            self.refresh_animation_shortcuts()
            self.refresh_navigation_shortcuts()
            self.mouse_click_navigation = click_navigation.isChecked()
            self.gallery.mouse_click_navigation = self.mouse_click_navigation
            self.settings.setValue('keys/mouse_click_navigation', self.mouse_click_navigation)
            self.gallery.bindings = self.bindings
            self.gallery.wheel = 0
            self.gallery.mode = None
            self.gallery.held.clear()
            for k, v in values.items():
                self.settings.setValue('keys/' + k, v)
            dialog.accept()
        def restore():
            values.update(DEFAULTS)
            click_navigation.setChecked(True)
            refresh()
        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(restore)
        dialog.exec()
        self.gallery.setFocus()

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

