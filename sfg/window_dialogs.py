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
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from sfg.dialogs import BindCapture, StyledDialog, notice
from sfg.platform import protect_password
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

