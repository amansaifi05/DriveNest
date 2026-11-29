from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from app.core.transfers import describe
from app.models.mount import MountState
from app.ui.icons import drive_pixmap
from app.ui.styles import badge_style

CLOUD = {"checking": ("Checking cloud...", "wait"), "connected": ("● Connected", "good"),
         "disconnected": ("● Disconnected", "bad")}
DRIVE = {MountState.STOPPED: ("Unmounted", "off"), MountState.STARTING: ("Mounting...", "wait"),
         MountState.MOUNTED: ("Mounted", "good"), MountState.RETRYING: ("Retrying...", "wait"),
         MountState.FAILED: ("Mount failed", "bad")}


def label(text="", name=""):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.PlainText)
    return widget


def button(text, on_click, name=""):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda _=False: on_click())
    return widget


class Card(QFrame):
    """One account: picture, details, both statuses and its own buttons."""

    def __init__(self, account_id, emit):
        super().__init__()
        self.setObjectName("card")
        self.mounted_action = "mount"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        top = QHBoxLayout()
        self.picture = QLabel()
        top.addWidget(self.picture)
        names = QVBoxLayout()
        self.name, self.details = label(name="name"), label(name="muted")
        names.addWidget(self.name)
        names.addWidget(self.details)
        top.addLayout(names, 1)
        self.cloud, self.drive = QLabel(), QLabel()
        top.addWidget(self.cloud)
        top.addWidget(self.drive)
        outer.addLayout(top)
        self.error = label(name="muted")
        self.error.setWordWrap(True)
        outer.addWidget(self.error)
        self.upload_text, self.upload_files = label(name="name"), label(name="muted")
        self.upload_text.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        for widget in (self.upload_text, self.bar, self.upload_files):
            widget.hide()
            outer.addWidget(widget)
        row = QHBoxLayout()
        row.addStretch()
        self.toggle = button("Mount", lambda: emit(self.mounted_action, account_id), "primary")
        self.open = button("Open drive", lambda: emit("open", account_id))
        self.edit = button("Edit", lambda: emit("edit", account_id))
        for widget in (self.toggle, self.open, button("Check connection", lambda: emit("check", account_id)),
                       self.edit, button("Remove", lambda: emit("remove", account_id), "danger")):
            row.addWidget(widget)
        outer.addLayout(row)

    def show_account(self, a, state, error, cloud, cloud_error):
        if getattr(self, "provider", None) != a.provider:
            self.provider = a.provider
            self.picture.setPixmap(drive_pixmap(a.provider))
        self.name.setText(a.label)
        cache = "no cache" if a.cache_mode == "off" else f"{a.cache_mode} cache, {a.cache_max_gb} GB"
        auto = "auto-mount on" if a.auto_mount else "auto-mount off"
        self.details.setText(f"{a.provider}  ·  Drive {a.letter}:  ·  {cache}  ·  {auto}")
        for widget, (text, kind) in ((self.cloud, CLOUD[cloud]), (self.drive, DRIVE[state])):
            if widget.text() != text:
                widget.setText(text)
                widget.setStyleSheet(badge_style(kind))
        message = error or cloud_error
        self.error.setText(message[-300:])
        self.error.setToolTip(message)
        self.error.setVisible(bool(message))
        busy = state in (MountState.STARTING, MountState.RETRYING)
        mounted = state == MountState.MOUNTED
        self.mounted_action = "unmount" if mounted or busy else "mount"
        self.toggle.setText("Unmount" if mounted else "Cancel" if busy else "Mount")
        self.open.setEnabled(mounted)
        self.edit.setEnabled(not (mounted or busy))


    def show_upload(self, status, mounted, cache_off):
        """status is an UploadStatus, or None when progress is not available."""
        text, files, busy = "", "", False
        if mounted and cache_off:
            text = "Upload progress is not available with cache mode off."
        elif mounted and status is None:
            text = "Checking uploads..."
        elif mounted and not status.active:
            text = "✓ No uploads waiting"
        elif mounted:
            text, busy = describe(status), bool(status.uploading or status.waiting)
            lines = [f"{'⬆' if p is not None else '…'}  {name[-70:]}  —  "
                     f"{f'{p}%' if p is not None else 'waiting'}" for name, p in status.files[:4]]
            if len(status.files) > 4:
                lines.append(f"and {len(status.files) - 4} more")
            files = "\n".join(lines)
        self.upload_text.setText(text)
        self.upload_text.setVisible(bool(text))
        self.upload_files.setText(files)
        self.upload_files.setVisible(bool(files))
        self.bar.setVisible(busy)
        if busy:
            self.bar.setValue(status.percent)
            self.bar.setFormat(f"{status.percent}%")


class Dashboard(QWidget):
    action = Signal(str, int)

    def __init__(self):
        super().__init__()
        self.cards = {}
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 18, 12, 14)
        logo = QLabel()
        logo.setPixmap(drive_pixmap("DriveNest", 44))
        side.addWidget(logo)
        side.addWidget(label("DriveNest", "brand"))
        side.addSpacing(18)
        for text, name in (("Import remote", "import"), ("Advanced setup", "console"),
                           ("Settings", "settings"), ("Check for updates", "updates"),
                           ("Open logs", "logs"), ("About", "about")):
            side.addWidget(button(text, lambda n=name: self.action.emit(n, 0)))
        side.addStretch()
        side.addWidget(button("Quit", lambda: self.action.emit("quit", 0)))
        root.addWidget(sidebar)

        content = QWidget()
        content.setObjectName("content")
        body = QVBoxLayout(content)
        body.setContentsMargins(24, 20, 24, 16)
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.addWidget(label("My cloud drives", "title"))
        titles.addWidget(label("A home for all your cloud storage and drives", "muted"))
        header.addLayout(titles, 1)
        header.addWidget(button("+  Add cloud account", lambda: self.action.emit("add", 0), "primary"))
        body.addLayout(header)
        self.status = label(name="muted")
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QWidget()
        holder.setObjectName("cards")
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 6, 0, 0)
        self.list.setSpacing(12)
        self.empty = label("No drives yet. Click “Add cloud account” to connect one.", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.list.addWidget(self.empty)
        self.list.addStretch()
        scroll.setWidget(holder)
        body.addWidget(scroll, 1)
        root.addWidget(content, 1)

    def set_status(self, rclone: bool, winfsp: bool, encryption: str, detail: str):
        self.status.setText(f"Rclone: {'Found' if rclone else 'Missing'}   ·   "
                            f"WinFsp: {'Installed' if winfsp else 'Missing'}   ·   "
                            f"Sign-in encryption: {encryption}")
        self.status.setToolTip(detail)

    def set_rows(self, rows):
        """Update cards in place; rows are (account, state, error, cloud, cloud_error)."""
        ids = [r[0].id for r in rows]
        if ids != list(self.cards):
            for card in self.cards.values():
                card.hide()
                card.deleteLater()
            self.cards = {i: Card(i, self.action.emit) for i in ids}
            for position, card in enumerate(self.cards.values()):
                self.list.insertWidget(position, card)
        self.empty.setVisible(not rows)
        for row in rows:
            self.cards[row[0].id].show_account(*row)

    def set_uploads(self, rows, uploads):
        for account, state, *_ in rows:
            self.cards[account.id].show_upload(uploads.get(account.remote), state == MountState.MOUNTED,
                                               account.cache_mode == "off")
